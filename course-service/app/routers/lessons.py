"""
Lesson Management API endpoints
REFACTORED: Thin wrapper — no business logic here.

Architecture:
    Router (HTTP handling) → LessonService (business logic)
        → course_repository + module_repository + lesson_repository
"""
from fastapi import APIRouter, Depends, status
from typing import List

from app.dependencies import get_current_user, get_current_instructor, get_lesson_service
from app.services.lesson_service import LessonService
from app.schemas.lesson import LessonCreate, LessonUpdate, LessonOut

router = APIRouter(
    prefix="/courses/{course_id}/modules/{module_id}/lessons",
    tags=["lessons"]
)

# ── RBAC enforcement via Depends() ────────────────────────────────
# get_current_user       → any authenticated user
# get_current_instructor → instructor or admin only

# RBAC: instructor or admin only
@router.post("/", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
async def create_lesson(
    course_id: int,
    module_id: int,
    lesson_data: LessonCreate,
    current_user: dict = Depends(get_current_instructor),
    service: LessonService = Depends(get_lesson_service)
):
    """Create a lesson within a module"""
    return await service.create_lesson(course_id, module_id, lesson_data, current_user["user_id"])


# RBAC: any authenticated user
@router.get("/", response_model=List[LessonOut])
async def list_lessons(
    course_id: int,
    module_id: int,
    current_user: dict = Depends(get_current_user),
    service: LessonService = Depends(get_lesson_service)
):
    """List all lessons in a module"""
    return await service.list_lessons(course_id, module_id)


# RBAC: any authenticated user
@router.get("/{lesson_id}", response_model=LessonOut)
async def get_lesson(
    course_id: int,
    module_id: int,
    lesson_id: int,
    current_user: dict = Depends(get_current_user),
    service: LessonService = Depends(get_lesson_service)
):
    """Get a specific lesson"""
    return await service.get_lesson(course_id, module_id, lesson_id)


# RBAC: instructor or admin only
@router.put("/{lesson_id}", response_model=LessonOut)
async def update_lesson(
    course_id: int,
    module_id: int,
    lesson_id: int,
    lesson_data: LessonUpdate,
    current_user: dict = Depends(get_current_instructor),
    service: LessonService = Depends(get_lesson_service)
):
    """Update a lesson"""
    return await service.update_lesson(
        course_id, module_id, lesson_id, lesson_data, current_user["user_id"]
    )


# RBAC: instructor or admin only
@router.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(
    course_id: int,
    module_id: int,
    lesson_id: int,
    current_user: dict = Depends(get_current_instructor),
    service: LessonService = Depends(get_lesson_service)
):
    """Delete a lesson"""
    await service.delete_lesson(course_id, module_id, lesson_id, current_user["user_id"])
