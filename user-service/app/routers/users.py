"""
Users router for User Service

Endpoints:
- GET /users/me: Get current user profile (protected)
- PATCH /users/me: Update own profile name (protected)
- PATCH /users/me/password: Change own password (protected)
- GET /users/{id}: Get user metadata (for other services)
- PATCH /users/{id}/role: Update user role (admin-only)

Architecture:
Router (thin wrapper) → Service Layer (business logic) → Repository (data access)
"""
from fastapi import APIRouter, Depends, status

from app.schemas.user import UserOut, UserRoleUpdate, UserUpdate, PasswordChange
from app.services.user_service import UserService
from app.dependencies import get_current_active_user, get_admin_user, get_user_service
from app.models.user import User

router = APIRouter(prefix="/users", tags=["Users"])

# ── RBAC enforcement happens via Depends() on each endpoint ───────
# get_current_active_user → any authenticated user (student/instructor/admin)
# get_admin_user          → admin role only

# RBAC: any authenticated user
@router.get("/me", response_model=UserOut)
async def get_current_user_profile(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get current authenticated user's profile
    Args:
        current_user: Current user from JWT token (already fetched from DB
    Returns:
        User profile data
    """
    # User already fetched, just return it
    return current_user


# RBAC: any authenticated user
@router.patch("/me", response_model=UserOut)
async def update_my_profile(
    profile_data: UserUpdate,
    current_user: User = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service)
):
    """Update current user's display name"""
    return await user_service.update_user_profile(current_user, profile_data.name)


# RBAC: any authenticated user
@router.patch("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_my_password(
    password_data: PasswordChange,
    current_user: User = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service)
):
    """Change current user's password"""
    await user_service.change_password(
        current_user,
        password_data.current_password,
        password_data.new_password
    )


# RBAC: any authenticated user
@router.get("/{user_id}", response_model=UserOut)
async def get_user_metadata(
    user_id: int,
    current_user: User = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service)  # ✅ db injected internally
):
    """
    Get user metadata by ID

    REFACTORED: Router is now a thin wrapper
    - No business logic here ✅
    - No database session here ✅
    - Service handles lookup internally ✅

    Internal/metadata endpoint for other services
    Protected - requires authentication

    Future enhancement: Use API key for inter-service auth

    Args:
        user_id: ID of user to retrieve
        current_user: Current authenticated user
        user_service: Injected user service (has db internally)

    Returns:
        User metadata

    Raises:
        HTTPException 404: If user not found (raised by service)
    """
    # ✅ Router job: Just call service and return result
    user = await user_service.get_user_by_id(user_id)
    return user


# RBAC: admin only — get_admin_user raises 403 if role != ADMIN
@router.patch("/{user_id}/role", response_model=UserOut)
async def update_role(
    user_id: int,
    role_data: UserRoleUpdate,
    admin_user: User = Depends(get_admin_user),
    user_service: UserService = Depends(get_user_service)  # ✅ db injected internally
):
    """
    Update user role

    REFACTORED: Router is now a thin wrapper
    - No business logic here ✅
    - No database session here ✅
    - Service handles role update with business rules ✅

    Admin-only endpoint - requires admin privileges

    Args:
        user_id: ID of user to update
        role_data: New role data
        admin_user: Current admin user (from dependency)
        user_service: Injected user service (has db internally)

    Returns:
        Updated user data

    Raises:
        HTTPException 400: If trying to change own role (raised by service)
        HTTPException 404: If user not found (raised by service)
        HTTPException 403: If current user is not admin (raised by dependency)
    """
    # ✅ Router job: Just call service and return result
    updated_user = await user_service.update_user_role(
        user_id=user_id,
        new_role=role_data.role,
        requester=admin_user
    )
    return updated_user