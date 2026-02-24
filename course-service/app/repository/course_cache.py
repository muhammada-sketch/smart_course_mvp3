"""
Redis cache operations for Course.

Responsibility: how to talk to Redis for course data.
The service layer decides *when* to cache; this file decides *how*.

SoC boundary:
    course_repository.py  → how to talk to Postgres
    course_cache.py       → how to talk to Redis
"""
from typing import Optional
from app.core.cache import get_cached, set_cached, delete_cached


def _cache_key(course_id: int) -> str:
    return f"course:{course_id}"


def course_to_cache_dict(course) -> dict:
    """Serialize a Course ORM model to a JSON-safe dict for Redis storage."""
    return {
        "id": course.id,
        "instructor_id": course.instructor_id,
        "title": course.title,
        "description": course.description,
        "tags": course.tags,
        "difficulty": course.difficulty.value,
        "category": course.category,
        "status": course.status.value,
        "workflow_id": course.workflow_id,
        "created_at": course.created_at.isoformat(),
        "updated_at": course.updated_at.isoformat() if course.updated_at else None,
        "published_at": course.published_at.isoformat() if course.published_at else None
    }


async def get_cached_course(course_id: int) -> Optional[dict]:
    """Return cached course dict or None on cache miss."""
    return await get_cached(_cache_key(course_id))


async def set_cached_course(course_id: int, course) -> None:
    """Write course to Redis cache (write-through)."""
    await set_cached(_cache_key(course_id), course_to_cache_dict(course))


async def invalidate_course(course_id: int) -> None:
    """Remove course from Redis cache."""
    await delete_cached(_cache_key(course_id))
