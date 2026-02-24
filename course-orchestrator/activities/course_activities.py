"""
Course Orchestrator Activities

ALL I/O is done via HTTP calls to Course Service API.
Activities NEVER touch the database directly.
The Course Service owns its DB, Redis cache, and Kafka.
"""
from temporalio import activity
from dataclasses import dataclass
from typing import Optional, List, Dict, Any
import httpx
import logging
from core.config import get_settings

logger = logging.getLogger(__name__)


def _course_service_url() -> str:
    return get_settings().course_service_url


# ─────────────────────────────────────────────
# Result dataclasses
# ─────────────────────────────────────────────

@dataclass
class ValidationResult:
    is_valid: bool
    message: str
    module_count: int = 0
    lesson_count: int = 0


@dataclass
class ChunkResult:
    chunk_count: int
    chunks: List[str]


@dataclass
class EmbeddingResult:
    embedding_count: int
    success: bool


# ─────────────────────────────────────────────
# Activities — HTTP calls to Course Service
# ─────────────────────────────────────────────

@activity.defn
async def validate_course_content(course_id: int) -> ValidationResult:
    """
    Ask Course Service to validate course content.
    GET /internal/courses/{id}/validate
    """
    activity.logger.info(f"Validating course {course_id} via Course Service API")

    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{_course_service_url()}/internal/courses/{course_id}/validate",
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()

    return ValidationResult(
        is_valid=data["is_valid"],
        message=data["message"],
        module_count=data.get("module_count", 0),
        lesson_count=data.get("lesson_count", 0)
    )


@activity.defn
async def update_course_status(
    course_id: int,
    status: str,
    workflow_id: Optional[str] = None,
    published_at: Optional[str] = None
) -> Dict[str, Any]:
    """
    Tell Course Service to update course status.
    PATCH /internal/courses/{id}/status
    """
    activity.logger.info(f"Updating course {course_id} status to {status}")

    payload: Dict[str, Any] = {"status": status}
    if workflow_id:
        payload["workflow_id"] = workflow_id
    if published_at:
        payload["published_at"] = published_at

    async with httpx.AsyncClient() as client:
        response = await client.patch(
            f"{_course_service_url()}/internal/courses/{course_id}/status",
            json=payload,
            timeout=30.0
        )
        response.raise_for_status()
        return response.json()


@activity.defn
async def chunk_course_content(course_id: int) -> ChunkResult:
    """Placeholder — Week 3 will implement actual chunking."""
    activity.logger.info(f"Chunking course {course_id} (placeholder)")
    return ChunkResult(chunk_count=0, chunks=[])


@activity.defn
async def generate_embeddings(chunks: List[str]) -> EmbeddingResult:
    """Placeholder — Week 3 will implement actual embedding generation."""
    activity.logger.info(f"Generating embeddings for {len(chunks)} chunks (placeholder)")
    return EmbeddingResult(embedding_count=0, success=True)


@activity.defn
async def publish_course_event(
    course_id: int,
    instructor_id: int,
    title: str,
    status: str,
    published_at: str
) -> bool:
    """
    Tell Course Service to emit the course.published Kafka event.
    POST /internal/courses/{id}/publish-event
    """
    activity.logger.info(f"Requesting Course Service to emit publish event for course {course_id}")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{_course_service_url()}/internal/courses/{course_id}/publish-event",
            json={
                "instructor_id": instructor_id,
                "title": title,
                "status": status,
                "published_at": published_at
            },
            timeout=30.0
        )

    if response.status_code == 200:
        activity.logger.info(f"Course {course_id} publish event emitted successfully")
        return True

    activity.logger.warning(f"Publish event failed for course {course_id}: {response.status_code}")
    return False


@activity.defn
async def update_cache(course_id: int) -> bool:
    """
    Tell Course Service to refresh its Redis cache.
    POST /internal/courses/{id}/cache/refresh
    """
    activity.logger.info(f"Requesting Course Service to refresh cache for course {course_id}")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{_course_service_url()}/internal/courses/{course_id}/cache/refresh",
            timeout=30.0
        )

    return response.status_code == 200


@activity.defn
async def compensate_course_status(course_id: int, previous_status: str) -> bool:
    """
    Compensation: roll back course status via Course Service API.
    PATCH /internal/courses/{id}/status
    """
    activity.logger.info(f"Compensating course {course_id} → rolling back to {previous_status}")

    async with httpx.AsyncClient() as client:
        response = await client.patch(
            f"{_course_service_url()}/internal/courses/{course_id}/status",
            json={"status": previous_status},
            timeout=30.0
        )

    return response.status_code == 200


@activity.defn
async def compensate_cache(course_id: int) -> bool:
    """
    Compensation: tell Course Service to invalidate its Redis cache.
    DELETE /internal/courses/{id}/cache
    """
    activity.logger.info(f"Compensating cache for course {course_id}")

    async with httpx.AsyncClient() as client:
        response = await client.delete(
            f"{_course_service_url()}/internal/courses/{course_id}/cache",
            timeout=30.0
        )

    return response.status_code == 200
