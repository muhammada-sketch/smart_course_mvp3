"""
Course Management API endpoints
Architecture:
    Router (HTTP handling) → CourseService (business logic)
        → course_repository (Postgres) + course_cache (Redis)
"""
from fastapi import APIRouter, Depends, status, Query
from typing import List, Optional

from app.dependencies import get_current_instructor, get_current_user, get_course_service
from app.services.course_service import CourseService
from app.schemas.course import CourseCreate, CourseUpdate, CourseOut, PublishResponse

router = APIRouter(prefix="/courses", tags=["courses"])

# ── RBAC enforcement via Depends() ────────────────────────────────
# get_current_user        → any authenticated user (student/instructor/admin)
# get_current_instructor  → instructor or admin only
# Role check happens inside dependencies.py, not here.

# RBAC: instructor or admin only
@router.post("/", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
async def create_course(
    course_data: CourseCreate,
    current_user: dict = Depends(get_current_instructor),
    service: CourseService = Depends(get_course_service)
):
    """Create a new course (instructor only)"""
    return await service.create_course(course_data, current_user["user_id"])


# RBAC: any authenticated user
@router.get("/{course_id}", response_model=CourseOut)
async def get_course(
    course_id: int,
    current_user: dict = Depends(get_current_user),
    service: CourseService = Depends(get_course_service)
):
    """Get course by ID — cache-first, falls back to DB"""
    return await service.get_course(course_id)


# RBAC: any authenticated user
@router.get("/", response_model=List[CourseOut])
async def list_courses(
    skip: int = 0,
    limit: int = 100,
    my_courses: bool = False,
    search: Optional[str] = Query(None, description="Filter courses by title (case-insensitive substring match)"),
    current_user: dict = Depends(get_current_user),
    service: CourseService = Depends(get_course_service)
):
    """List/search courses. Use ?search=python to filter by title, my_courses=true to filter by current user."""
    return await service.list_courses(skip, limit, my_courses, current_user["user_id"], search)


# RBAC: instructor or admin only
@router.put("/{course_id}", response_model=CourseOut)
async def update_course(
    course_id: int,
    course_data: CourseUpdate,
    current_user: dict = Depends(get_current_instructor),
    service: CourseService = Depends(get_course_service)
):
    """Update course (instructor must own the course)"""
    return await service.update_course(course_id, course_data, current_user["user_id"])


# RBAC: instructor or admin only
@router.post("/{course_id}/publish", response_model=PublishResponse)
async def publish_course(
    course_id: int,
    current_user: dict = Depends(get_current_instructor),
    service: CourseService = Depends(get_course_service)
):
    """Publish course — triggers Temporal workflow"""
    return await service.publish_course(course_id, current_user["user_id"])


# RBAC: instructor or admin only
@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_course(
    course_id: int,
    current_user: dict = Depends(get_current_instructor),
    service: CourseService = Depends(get_course_service)
):
    """Delete course (instructor must own the course)"""
    await service.delete_course(course_id, current_user["user_id"])
