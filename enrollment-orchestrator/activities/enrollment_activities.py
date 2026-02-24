"""
Enrollment Orchestrator Activities

ALL I/O is done via HTTP calls to Enrollment Service API.
Activities NEVER touch the database directly.
The Enrollment Service owns its DB and Kafka.
"""
from temporalio import activity
from dataclasses import dataclass
from typing import Optional, Dict, Any
import httpx
import logging
from core.config import get_settings

logger = logging.getLogger(__name__)


def _enrollment_service_url() -> str:
    return get_settings().enrollment_service_url


# ─────────────────────────────────────────────
# Result dataclasses
# ─────────────────────────────────────────────

@dataclass
class EnrollmentValidation:
    is_valid: bool
    message: str
    enrollment_data: Optional[Dict[str, Any]] = None


# ─────────────────────────────────────────────
# Activities — HTTP calls to Enrollment Service
# ─────────────────────────────────────────────

@activity.defn
async def validate_enrollment(enrollment_id: int) -> EnrollmentValidation:
    """
    Ask Enrollment Service to validate enrollment exists.
    GET /internal/enrollments/{id}
    """
    activity.logger.info(f"Validating enrollment {enrollment_id} via Enrollment Service API")

    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{_enrollment_service_url()}/internal/enrollments/{enrollment_id}",
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()

    return EnrollmentValidation(
        is_valid=data["is_valid"],
        message=data["message"],
        enrollment_data=data.get("enrollment_data")
    )


@activity.defn
async def check_prerequisites(user_id: int, course_id: int) -> bool:
    """Placeholder — Week 3 will implement actual prerequisite checking."""
    activity.logger.info(
        f"Checking prerequisites for user_id={user_id}, course_id={course_id} (placeholder)"
    )
    return True


@activity.defn
async def check_capacity(course_id: int) -> bool:
    """Placeholder — Week 3 will implement actual capacity checking."""
    activity.logger.info(f"Checking capacity for course_id={course_id} (placeholder)")
    return True


@activity.defn
async def initialize_progress(enrollment_id: int, course_id: int) -> Dict[str, Any]:
    """
    Tell Enrollment Service to initialize progress records for this enrollment.
    POST /internal/enrollments/{id}/progress/initialize
    """
    activity.logger.info(
        f"Requesting progress initialization for enrollment_id={enrollment_id}, "
        f"course_id={course_id}"
    )

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{_enrollment_service_url()}/internal/enrollments/{enrollment_id}/progress/initialize",
            json={"course_id": course_id},
            timeout=60.0
        )
        response.raise_for_status()
        return response.json()


@activity.defn
async def emit_enrollment_event(
    enrollment_id: int,
    user_id: int,
    course_id: int,
    enrolled_at: str
) -> bool:
    """
    Tell Enrollment Service to emit the enrollment.created Kafka event.
    POST /internal/enrollments/{id}/emit-event
    """
    activity.logger.info(
        f"Requesting Enrollment Service to emit event for enrollment {enrollment_id}"
    )

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{_enrollment_service_url()}/internal/enrollments/{enrollment_id}/emit-event",
            json={
                "user_id": user_id,
                "course_id": course_id,
                "enrolled_at": enrolled_at
            },
            timeout=30.0
        )

    if response.status_code == 200:
        activity.logger.info(f"Enrollment {enrollment_id} event emitted successfully")
        return True

    activity.logger.warning(
        f"Event emission failed for enrollment {enrollment_id}: {response.status_code}"
    )
    return False


@activity.defn
async def send_notification(user_id: int, course_id: int, enrollment_id: int) -> bool:
    """Placeholder — Week 3 will implement actual notifications."""
    activity.logger.info(
        f"Sending notification for enrollment_id={enrollment_id} (placeholder)"
    )
    return True


@activity.defn
async def compensate_enrollment_status(enrollment_id: int) -> bool:
    """
    Compensation: Tell Enrollment Service to mark enrollment as FAILED.
    PATCH /internal/enrollments/{id}/compensate
    """
    activity.logger.info(
        f"Compensating enrollment {enrollment_id} → marking as failed"
    )

    async with httpx.AsyncClient() as client:
        response = await client.patch(
            f"{_enrollment_service_url()}/internal/enrollments/{enrollment_id}/compensate",
            timeout=30.0
        )

    return response.status_code == 200


@activity.defn
async def compensate_progress(enrollment_id: int) -> bool:
    """
    Compensation: Tell Enrollment Service to delete progress records.
    DELETE /internal/enrollments/{id}/progress
    """
    activity.logger.info(
        f"Compensating progress for enrollment {enrollment_id}"
    )

    async with httpx.AsyncClient() as client:
        response = await client.delete(
            f"{_enrollment_service_url()}/internal/enrollments/{enrollment_id}/progress",
            timeout=30.0
        )

    return response.status_code == 200
