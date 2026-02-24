"""
Internal endpoints for Course Service

Called exclusively by course-orchestrator (Temporal activities) and enrollment-service.
NOT protected by auth middleware — only accessible within the Docker network.

Architecture: thin router — all logic lives in CourseService.
"""
from fastapi import APIRouter, Depends
from typing import Optional
from pydantic import BaseModel

from app.dependencies import get_course_service
from app.services.course_service import CourseService

router = APIRouter(prefix="/internal", tags=["internal"])


# ─────────────────────────────────────────────
# Request schemas (internal only)
# ─────────────────────────────────────────────

class StatusUpdateRequest(BaseModel):
    status: str
    workflow_id: Optional[str] = None
    published_at: Optional[str] = None


class PublishEventRequest(BaseModel):
    instructor_id: int
    title: str
    status: str
    published_at: str


# ─────────────────────────────────────────────
# Endpoints — thin wrappers, one line each
# ─────────────────────────────────────────────

@router.get("/courses/{course_id}/validate")
async def validate_course_content(
    course_id: int,
    service: CourseService = Depends(get_course_service)
):
    """Step 1 of publishing saga — validate course has modules and lessons."""
    return await service.validate_for_publishing(course_id)


@router.patch("/courses/{course_id}/status")
async def update_course_status(
    course_id: int,
    body: StatusUpdateRequest,
    service: CourseService = Depends(get_course_service)
):
    """Steps 2, 7, and compensation of publishing saga — update course status."""
    return await service.update_publishing_status(
        course_id, body.status, body.workflow_id, body.published_at
    )


@router.post("/courses/{course_id}/publish-event")
async def publish_course_event(
    course_id: int,
    body: PublishEventRequest,
    service: CourseService = Depends(get_course_service)
):
    """Step 5 of publishing saga — emit course.published Kafka event."""
    return await service.emit_publish_event(
        course_id, body.instructor_id, body.title, body.status, body.published_at
    )


@router.post("/courses/{course_id}/cache/refresh")
async def refresh_course_cache(
    course_id: int,
    service: CourseService = Depends(get_course_service)
):
    """Step 6 of publishing saga — refresh Redis cache with READY status."""
    return await service.refresh_cache(course_id)


@router.get("/courses/{course_id}/enrollment-info")
async def get_course_enrollment_info(
    course_id: int,
    service: CourseService = Depends(get_course_service)
):
    """Called by enrollment-service before creating an enrollment."""
    return await service.get_enrollment_info(course_id)


@router.delete("/courses/{course_id}/cache")
async def invalidate_course_cache(
    course_id: int,
    service: CourseService = Depends(get_course_service)
):
    """Compensation rollback — invalidate Redis cache."""
    return await service.invalidate_cache(course_id)
