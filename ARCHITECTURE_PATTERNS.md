# Architecture Patterns - SmartCourse Services

**Quick Reference Guide for Development Team**

---

## 🎯 Current Architecture Pattern

```
Router (Thin Wrapper) → Service Layer (Business Logic) → Repository (Data Access) → Model (Database)
```

---

## 📐 Layer Responsibilities

| Layer | Responsibility | What it Does | What it DOESN'T Do |
|-------|---------------|--------------|-------------------|
| **Router** | HTTP handling | • Receive request<br>• Validate input (Pydantic)<br>• Call service<br>• Return response | ❌ Business logic<br>❌ Database queries<br>❌ Data validation beyond Pydantic |
| **Service** | Business logic | • Enforce business rules<br>• Orchestrate operations<br>• Call repositories<br>• Transform data<br>• Raise business errors | ❌ HTTP concerns<br>❌ Direct database access<br>❌ Request/Response handling |
| **Repository (CRUD)** | Data access | • Execute queries<br>• Create/Read/Update/Delete<br>• Return model objects | ❌ Business rules<br>❌ Data transformation<br>❌ Authorization |
| **Model** | Data structure | • Define database tables<br>• Column definitions<br>• Relationships | ❌ Business logic<br>❌ Validation |

---

## 🔧 How to Add a New Feature

### Example: Add "Deactivate User" Feature

#### Step 1: Add to Model (if needed)
```python
# app/models/user.py
class User(Base):
    __tablename__ = "users"
    # ... existing fields ...
    is_active = Column(Boolean, default=True)  # Add new field
```

#### Step 2: Add to Repository (data access)
```python
# app/crud/user.py
async def deactivate_user(db: AsyncSession, user_id: int) -> Optional[User]:
    """
    Deactivate user (pure data access - no business logic)
    """
    user = await get_user_by_id(db, user_id)
    if not user:
        return None

    user.is_active = False
    await db.commit()
    await db.refresh(user)

    return user
```

#### Step 3: Add to Service (business logic)
```python
# app/services/user_service.py
class UserService:
    async def deactivate_user(
        self,
        db: AsyncSession,
        user_id: int,
        requester: User
    ) -> User:
        """
        Deactivate user with business rules
        """
        # Business Rule 1: Only admins can deactivate
        if requester.role != UserRole.ADMIN:
            raise HTTPException(403, "Admin access required")

        # Business Rule 2: Cannot deactivate yourself
        if requester.id == user_id:
            raise HTTPException(400, "Cannot deactivate your own account")

        # Business Rule 3: User must exist
        user = await user_repository.get_user_by_id(db, user_id)
        if not user:
            raise HTTPException(404, "User not found")

        # Business Rule 4: User must be active
        if not user.is_active:
            raise HTTPException(400, "User is already deactivated")

        # Call repository
        deactivated_user = await user_repository.deactivate_user(db, user_id)

        # Future: Send notification email
        # await email_service.send_account_deactivated(user.email)

        return deactivated_user
```

#### Step 4: Add to Router (thin wrapper)
```python
# app/routers/users.py
@router.post("/{user_id}/deactivate", response_model=UserOut)
async def deactivate_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(get_admin_user),
    user_service: UserService = Depends(get_user_service)
):
    """
    Deactivate user account (admin only)
    """
    # Just call service and return
    user = await user_service.deactivate_user(
        db=db,
        user_id=user_id,
        requester=admin_user
    )
    return user
```

---

## ✅ Pattern Checklist

When writing code, ask yourself:

### For Routers:
- [ ] Does my router have more than 5 lines in the function body? (If yes, move logic to service)
- [ ] Am I checking business rules? (Move to service)
- [ ] Am I making database calls directly? (Move to service, which calls repository)
- [ ] Am I doing data transformation? (Move to service)

### For Services:
- [ ] Does my service contain HTTP-specific code (headers, status codes)? (Keep in router)
- [ ] Does my service make direct database queries? (Use repository instead)
- [ ] Are my business rules clearly documented?
- [ ] Can this logic be reused outside of HTTP endpoints?

### For Repositories:
- [ ] Does my repository contain business logic? (Move to service)
- [ ] Does my repository raise business exceptions? (Move to service)
- [ ] Is my repository pure data access?

---

## 🎨 Code Examples

### ✅ GOOD: Clear Separation

```python
# Router - Thin wrapper
@router.post("/enrollments")
async def create_enrollment(
    data: EnrollmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: EnrollmentService = Depends(get_enrollment_service)
):
    return await service.create_enrollment(db, data, current_user)

# Service - Business logic
class EnrollmentService:
    async def create_enrollment(self, db, data, user):
        # Check if course exists
        course = await course_repo.get_by_id(db, data.course_id)
        if not course:
            raise HTTPException(404, "Course not found")

        # Check if already enrolled
        existing = await enrollment_repo.get_by_user_and_course(
            db, user.id, data.course_id
        )
        if existing:
            return existing  # Idempotent

        # Create enrollment
        enrollment = await enrollment_repo.create(db, user.id, data.course_id)

        # Emit event
        await events.emit_enrollment_created(enrollment)

        return enrollment

# Repository - Data access
async def create(db, user_id, course_id):
    enrollment = Enrollment(user_id=user_id, course_id=course_id)
    db.add(enrollment)
    await db.commit()
    await db.refresh(enrollment)
    return enrollment
```

### ❌ BAD: Mixed Concerns

```python
# ❌ Everything in router
@router.post("/enrollments")
async def create_enrollment(
    data: EnrollmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # ❌ Business logic in router
    course = await db.execute(select(Course).where(Course.id == data.course_id))
    course = course.scalar_one_or_none()

    if not course:
        raise HTTPException(404, "Course not found")

    # ❌ More business logic
    existing = await db.execute(
        select(Enrollment).where(
            Enrollment.user_id == current_user.id,
            Enrollment.course_id == data.course_id
        )
    )
    existing = existing.scalar_one_or_none()

    if existing:
        return existing

    # ❌ Direct database manipulation
    enrollment = Enrollment(user_id=current_user.id, course_id=data.course_id)
    db.add(enrollment)
    await db.commit()

    # ❌ Event emission in router
    await kafka.send("enrollment.created", enrollment)

    return enrollment
```

---

## 🧪 Testing Strategy

### Test Pyramid

```
           /\
          /  \         E2E Tests (Few)
         /    \        - Full HTTP request → response
        /------\       - Tests entire stack
       /        \
      /  Service \     Service Tests (Many)
     /    Tests   \    - Test business logic
    /              \   - Mock repository layer
   /----------------\
  /  Repository Tests \ Repository Tests (Some)
 /                    \ - Test data access
/______________________\ - Use test database
```

### Service Layer Tests (Most Important)

```python
# tests/services/test_user_service.py
import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.user_service import UserService
from app.models.user import User, UserRole

@pytest.mark.asyncio
async def test_cannot_change_own_role():
    """Test business rule: Cannot change own role"""
    service = UserService()

    # Mock database and repository
    mock_db = AsyncMock()
    admin_user = User(id=1, role=UserRole.ADMIN)

    # Test: Admin trying to change their own role
    with pytest.raises(HTTPException) as exc:
        await service.update_user_role(
            db=mock_db,
            user_id=1,  # Same as admin_user.id
            new_role=UserRole.STUDENT,
            requester=admin_user
        )

    assert exc.value.status_code == 400
    assert "Cannot modify your own role" in exc.value.detail

@pytest.mark.asyncio
async def test_deactivate_nonexistent_user():
    """Test business rule: User must exist"""
    service = UserService()

    # Mock repository to return None (user not found)
    with patch('app.crud.user.get_user_by_id', return_value=None):
        mock_db = AsyncMock()
        admin_user = User(id=1, role=UserRole.ADMIN)

        with pytest.raises(HTTPException) as exc:
            await service.deactivate_user(
                db=mock_db,
                user_id=999,
                requester=admin_user
            )

        assert exc.value.status_code == 404
        assert "User not found" in exc.value.detail
```

---

## 🔄 Migration Guide (For Existing Code)

### If You Have Business Logic in Routers:

1. **Identify the business logic**
   ```python
   # In router - identify what's business logic
   if existing_user:  # ← Business rule
       raise HTTPException(400, "Already exists")  # ← Business rule
   ```

2. **Create service method**
   ```python
   # services/your_service.py
   class YourService:
       async def your_method(self, db, data):
           # Move business logic here
           if existing_user:
               raise HTTPException(400, "Already exists")
   ```

3. **Update router to call service**
   ```python
   # routers/your_router.py
   @router.post("/endpoint")
   async def endpoint(
       data: Schema,
       service: YourService = Depends(get_your_service)
   ):
       return await service.your_method(db, data)
   ```

4. **Test both layers**
   ```python
   # Test service logic in isolation
   # Test router integration
   ```

---

## 📚 Further Reading

### Design Patterns
- **Repository Pattern**: https://martinfowler.com/eaaCatalog/repository.html
- **Service Layer Pattern**: https://martinfowler.com/eaaCatalog/serviceLayer.html
- **Dependency Injection**: https://en.wikipedia.org/wiki/Dependency_injection

### FastAPI Best Practices
- **Project Structure**: https://fastapi.tiangolo.com/tutorial/bigger-applications/
- **Testing**: https://fastapi.tiangolo.com/tutorial/testing/

---

## 🎯 Quick Decision Tree

**"Where should this code go?"**

```
Does it involve HTTP (request, response, headers, status codes)?
├─ YES → Router
└─ NO ↓

Does it enforce a business rule or orchestrate operations?
├─ YES → Service
└─ NO ↓

Does it interact with the database?
├─ YES → Repository
└─ NO ↓

Is it a data structure definition?
├─ YES → Model or Schema
└─ NO → Utility/Helper module
```

---

**Document maintained by:** SmartCourse Development Team
**Last updated:** February 18, 2026
**Pattern status:** ✅ Active - Use for all new features