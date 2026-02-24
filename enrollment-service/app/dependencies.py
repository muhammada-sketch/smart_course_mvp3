"""
Dependency injection for Enrollment Service
JWT authentication shared with User Service

RBAC matrix:
    POST /enrollments/                           → student           (get_current_student)
    GET  /enrollments/my                         → student           (get_current_student)
    GET  /enrollments/{id}                       → any auth user     (get_current_user)
    PATCH /enrollments/{id}/progress/{lesson_id} → student           (get_current_student)
    POST /enrollments/{id}/complete              → student           (get_current_student)
    /internal/*                                  → no auth (internal network only)
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import verify_token
from app.core.database import get_db
from app.services.enrollment import EnrollmentService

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


async def get_current_student(
    current_user: dict = Depends(get_current_user)
) -> dict:
    """
    Ensure current user is a student.
    Student-only operations: enroll, list own enrollments, update progress, complete.
    """
    if current_user["role"] != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students can perform this action"
        )
    return current_user


async def get_current_admin(
    current_user: dict = Depends(get_current_user)
) -> dict:
    """Ensure current user is an admin."""
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


def get_enrollment_service(db: AsyncSession = Depends(get_db)) -> EnrollmentService:
    """
    Inject EnrollmentService with db session.
    Routers use this — they never interact with db directly.
    """
    return EnrollmentService(db)
