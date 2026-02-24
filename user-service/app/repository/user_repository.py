"""
User Repository - Data Access Layer

Repository Pattern: Pure data access operations for User entity
- No business logic
- Direct database operations only
- Called by Service Layer

"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional
from app.models.user import User, UserRole
from app.core.security import hash_password, verify_password


async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    """
    Retrieve user by email address
     data access - no business logic

    Args:
        db: Async database session
        email: User's email address

    Returns:
        User object if found, None otherwise
    """
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: int) -> Optional[User]:
    """
    Retrieve user by ID
    Pure data access - no business logic

    Args:
        db: Async database session
        user_id: User's ID

    Returns:
        User object if found, None otherwise
    """
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def create_user(
    db: AsyncSession,
    email: str,
    password: str,
    name: Optional[str] = None,
    role: UserRole = UserRole.STUDENT
) -> User:
    hashed_password = hash_password(password)

    user = User(
        email=email,
        hashed_password=hashed_password,
        name=name,
        role=role
    )

    db.add(user)
    await db.commit()
    await db.refresh(user)

    return user


async def authenticate_user(
    db: AsyncSession,
    email: str,
    password: str
) -> Optional[User]:
    """
    Authenticate user by email and password
    Used in login flow

    Args:
        db: Async database session
        email: User's email address
        password: Plain text password to verify

    Returns:
        User object if authentication succeeds, None otherwise
    """
    user = await get_user_by_email(db, email)

    if not user:
        return None

    if not verify_password(password, user.hashed_password):
        return None

    return user


async def update_user_name(db: AsyncSession, user: User, name: str) -> User:
    """
    Update user's display name
    Pure data access - business rules enforced in Service Layer

    Args:
        db: Async database session
        user: User object to update
        name: New display name

    Returns:
        Updated User object
    """
    user.name = name
    await db.commit()
    await db.refresh(user)
    return user


async def update_user_password(db: AsyncSession, user: User, new_hashed_password: str) -> User:
    """
    Update user's hashed password
    Pure data access - password verification enforced in Service Layer

    Args:
        db: Async database session
        user: User object to update
        new_hashed_password: Already-hashed new password

    Returns:
        Updated User object
    """
    user.hashed_password = new_hashed_password
    await db.commit()
    await db.refresh(user)
    return user


async def update_user_role(
    db: AsyncSession,
    user_id: int,
    new_role: UserRole
) -> Optional[User]:
    """
    Update user role

    Args:
        db: Async database session
        user_id: ID of user to update
        new_role: New role to assign

    Returns:
        Updated User object if found, None otherwise
    """
    user = await get_user_by_id(db, user_id)

    if not user:
        return None
    user.role = new_role
    await db.commit()
    await db.refresh(user)

    return user