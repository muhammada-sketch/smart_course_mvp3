"""
Internal endpoints for Enrollment Service

Called exclusively by enrollment-orchestrator (Temporal activities).
NOT protected by auth middleware — only accessible within the Docker network.

Architecture: thin router — all logic lives in EnrollmentService.
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.dependencies import get_enrollment_service
from app.services.enrollment import EnrollmentService

router = APIRouter(prefix="/internal", tags=["internal"])


# ─────────────────────────────────────────────
# Request schemas (internal only)
# ─────────────────────────────────────────────

class ProgressInitRequest(BaseModel):
    course_id: int


class EmitEventRequest(BaseModel):
    user_id: int
    course_id: int
    enrolled_at: str


# ─────────────────────────────────────────────
# Endpoints — thin wrappers, one line each
# ─────────────────────────────────────────────

@router.get("/enrollments/{enrollment_id}")
async def validate_enrollment(
    enrollment_id: int,
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """Step 1 of enrollment saga — validate enrollment exists."""
    return await service.validate_enrollment(enrollment_id)


@router.post("/enrollments/{enrollment_id}/progress/initialize")
async def initialize_progress(
    enrollment_id: int,
    body: ProgressInitRequest,
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """Step 4 of enrollment saga — initialize progress records."""
    return await service.initialize_progress_records(enrollment_id, body.course_id)


@router.post("/enrollments/{enrollment_id}/emit-event")
async def emit_enrollment_event(
    enrollment_id: int,
    body: EmitEventRequest,
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """Step 5 of enrollment saga — emit enrollment.created Kafka event."""
    return await service.emit_enrollment_event(
        enrollment_id, body.user_id, body.course_id, body.enrolled_at
    )


@router.patch("/enrollments/{enrollment_id}/compensate")
async def compensate_enrollment(
    enrollment_id: int,
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """Compensation rollback — clear workflow_id to signal failure."""
    return await service.compensate_enrollment(enrollment_id)

@router.delete("/enrollments/{enrollment_id}/progress")
async def delete_progress(
    enrollment_id: int,
    service: EnrollmentService = Depends(get_enrollment_service)
):
    """Compensation rollback — delete all progress records."""
    return await service.delete_enrollment_progress(enrollment_id)
