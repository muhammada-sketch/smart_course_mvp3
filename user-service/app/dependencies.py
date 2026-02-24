"""
Authentication dependencies for User Service
Aligned with SmartCourse assignment - Role-based access control

RBAC matrix:
    POST /auth/register        → public (no auth)
    POST /auth/login           → public (no auth)
    GET  /users/me             → any authenticated user (get_current_active_user)
    PATCH /users/me            → any authenticated user (get_current_active_user)
    PATCH /users/me/password   → any authenticated user (get_current_active_user)
    GET  /users/{id}           → any authenticated user (get_current_active_user)
    PATCH /users/{id}/role     → admin only            (get_admin_user)

Provides:
- get_current_user: Extract and validate JWT token
- get_current_active_user: Ensures user is active (extendable)
- get_admin_user: Admin-only endpoint protection
- get_auth_service: Auth service dependency injection
- get_user_service: User service dependency injection
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer
from fastapi.security.http import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from app.database import get_db
from app.core.security import verify_token
from app.repository.user_repository import get_user_by_id
from app.models.user import User, UserRole
from app.services.auth_service import AuthService
from app.services.user_service import UserService

security = HTTPBearer()

# ══════════════════════════════════════════════════════════════════
# RBAC LAYER — all access control lives here, NOT in routers/services
#
# Call chain for every protected endpoint:
#   Request
#     └─► get_current_user            (Step 1: Authentication — valid JWT?)
#           └─► get_current_active_user   (Step 2a: any logged-in user)
#                 OR
#               get_admin_user            (Step 2b: admin role only)
# ══════════════════════════════════════════════════════════════════

# ── RBAC Step 1: Authentication ───────────────────────────────────
# Extracts Bearer token → verifies signature → fetches User from DB.
# Raises 401 if token is missing, expired, or user no longer exists.
# Every other RBAC function depends on this one.
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    token = credentials.credentials
    payload = verify_token(token)

    if payload is None:
        raise credentials_exception

    user_id: Optional[int] = payload.get("user_id")

    if user_id is None:
        raise credentials_exception

    user = await get_user_by_id(db, user_id)

    if user is None:
        raise credentials_exception

    return user


# ── RBAC Step 2a: Any authenticated user ──────────────────────────
# Gate for endpoints open to all roles (student / instructor / admin).
# Raises 401 automatically via get_current_user if not logged in.
async def get_current_active_user(
    current_user: User = Depends(get_current_user)  # RBAC enforced here
) -> User:
    # Future: check is_active flag here if needed
    return current_user


# ── RBAC Step 2b: Admin-only gate ─────────────────────────────────
# RBAC ENFORCED HERE — role check happens at this line.
# Only UserRole.ADMIN passes; all others get 403 Forbidden.
# Used by: PATCH /users/{id}/role
async def get_admin_user(
    current_user: User = Depends(get_current_user)
) -> User:
    if current_user.role != UserRole.ADMIN:   # ← RBAC role check
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


# ── Service injection (NOT RBAC) ──────────────────────────────────
# These supply the service layer to routers.  DB session is hidden
# inside the service so routers never touch it directly.
def get_auth_service(db: AsyncSession = Depends(get_db)) -> AuthService:
    return AuthService(db)

def get_user_service(db: AsyncSession = Depends(get_db)) -> UserService:
    return UserService(db)
