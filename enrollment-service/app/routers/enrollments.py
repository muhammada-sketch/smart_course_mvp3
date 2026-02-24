"""
Enrollment API endpoints
REFACTORED: Thin wrapper — no business logic here.

Architecture:
    Router (HTTP handling) → EnrollmentService (business logic) → CRUD (data access)
"""
from fastapi import APIRouter, Depends, status
from typing import List

from app.dependencies import get_current_student, get_current_user, get_enrollment_service
from app.services.enrollment import EnrollmentService
from app.schemas.enrollment import (
    EnrollmentCreate,
    EnrollmentOut,
    EnrollmentWithProgress,
    EnrollmentComplete
)
from app.schemas.progress import ProgressUpdate, ProgressOut

router = APIRouter(prefix="/enrollments", tags=["enrollments"])

# ── RBAC enforcement via Depends() ────────────────────────────────
# get_current_user    → any authenticated user
# get_current_student → student role only

# RBAC: student only
@router.post("/", response_model=EnrollmentOut, status_code=status.HTTP_201_CREATED)
async def create_enrollment(
    enrollment_data: EnrollmentCreate,
    current_user: dict = Depends(get_current_student),
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """Enroll student into a course (idempotent - returns existing enrollment if duplicate)"""
    return await service.create_enrollment(enrollment_data, current_user["user_id"])


# RBAC: student only
@router.get("/my", response_model=List[EnrollmentOut])
async def list_my_enrollments(
    skip: int = 0,
    limit: int = 100,
    current_user: dict = Depends(get_current_student),
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """List current user's enrollments"""
    return await service.list_user_enrollments(current_user["user_id"], skip, limit)


# RBAC: any authenticated user
@router.get("/{enrollment_id}", response_model=EnrollmentWithProgress)
async def get_enrollment_with_progress(
    enrollment_id: int,
    current_user: dict = Depends(get_current_user),
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """Get enrollment with progress details and completion percentage"""
    return await service.get_enrollment_with_progress(enrollment_id, current_user)


# RBAC: student only
@router.patch("/{enrollment_id}/progress/{lesson_id}", response_model=ProgressOut)
async def update_lesson_progress(
    enrollment_id: int,
    lesson_id: int,
    progress_data: ProgressUpdate,
    current_user: dict = Depends(get_current_student),
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """Mark lesson as complete"""
    return await service.update_lesson_progress(
        enrollment_id, lesson_id, progress_data, current_user["user_id"]
    )


# RBAC: student only
@router.post("/{enrollment_id}/complete", response_model=EnrollmentComplete)
async def complete_enrollment(
    enrollment_id: int,
    current_user: dict = Depends(get_current_student),
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """Mark enrollment as completed"""
    return await service.complete_enrollment(enrollment_id, current_user["user_id"])
