"""
Dependency injection for Course Management Service
JWT authentication shared with User Service

RBAC matrix:
    GET  /courses/            → any authenticated user (get_current_user)
    GET  /courses/{id}        → any authenticated user
    POST /courses/            → instructor, admin   (get_current_instructor)
    PUT  /courses/{id}        → instructor, admin
    POST /courses/{id}/publish → instructor, admin
    DELETE /courses/{id}      → instructor, admin
    GET      /modules/*       → any authenticated user
    POST/PUT/DELETE /modules/* → instructor, admin
    GET      /lessons/*       → any authenticated user
    POST/PUT/DELETE /lessons/* → instructor, admin
    /internal/*               → no auth (internal network only)
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import verify_token
from app.core.database import get_db
from app.services.course_service import CourseService
from app.services.module_service import ModuleService
from app.services.lesson_service import LessonService

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Validate JWT token and extract user info.
    Returns: dict with user_id, email, role
    """
    token = credentials.credentials
    payload = verify_token(token)

    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )

    user_id = payload.get("user_id")
    email = payload.get("email")
    role = payload.get("role")

    if not user_id or not email or not role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload"
        )

    return {"user_id": user_id, "email": email, "role": role}


# ── RBAC: instructor/admin gate ───────────────────────────────────
# RBAC ENFORCED HERE — role check at the if-statement below.
# Used by: POST/PUT/DELETE /courses, /modules, /lessons
async def get_current_instructor(
    current_user: dict = Depends(get_current_user)
) -> dict:
    if current_user["role"] not in ("instructor", "admin"):   # ← RBAC role check
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only instructors can perform this action"
        )
    return current_user


# ── RBAC: admin-only gate ─────────────────────────────────────────
# RBAC ENFORCED HERE — role check at the if-statement below.
async def get_current_admin(
    current_user: dict = Depends(get_current_user)
) -> dict:
    if current_user["role"] != "admin":   # ← RBAC role check
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


# ─────────────────────────────────────────────
# Service Layer Dependencies
# ─────────────────────────────────────────────

def get_course_service(db: AsyncSession = Depends(get_db)) -> CourseService:
    """Inject CourseService with db session. Routers never interact with db directly."""
    return CourseService(db)


def get_module_service(db: AsyncSession = Depends(get_db)) -> ModuleService:
    """Inject ModuleService with db session. Routers never interact with db directly."""
    return ModuleService(db)


def get_lesson_service(db: AsyncSession = Depends(get_db)) -> LessonService:
    """Inject LessonService with db session. Routers never interact with db directly."""
    return LessonService(db)
