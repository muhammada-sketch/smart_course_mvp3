"""
Lesson Service - Business logic layer

Responsibilities:
- Lesson CRUD within a module
- Course ownership and module existence enforcement

Architecture:
    Router (thin wrapper) → LessonService (business logic)
        → course_repository (ownership checks)
        → module_repository (module existence checks)
        → lesson_repository (lesson data access)
"""
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.repository import course_repository
from app.repository import module_repository
from app.repository import lesson_repository
from app.schemas.lesson import LessonCreate, LessonUpdate
import logging

logger = logging.getLogger(__name__)


class LessonService:
    """
    Business logic for lesson management.
    Holds db internally — routers never interact with db directly.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def _get_course_or_404(self, course_id: int):
        course = await course_repository.get_course_by_id(self.db, course_id)
        if not course:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Course not found"
            )
        return course

    async def _verify_ownership(self, course, instructor_id: int, action: str):
        if course.instructor_id != instructor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You can only {action} your own courses"
            )

    async def _get_module_or_404(self, module_id: int, course_id: int):
        module = await module_repository.get_module_by_id(self.db, module_id)
        if not module or module.course_id != course_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Module not found"
            )
        return module

    async def _get_lesson_or_404(self, lesson_id: int, module_id: int):
        lesson = await lesson_repository.get_lesson_by_id(self.db, lesson_id)
        if not lesson or lesson.module_id != module_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Lesson not found"
            )
        return lesson

    async def create_lesson(
        self, course_id: int, module_id: int, lesson_data: LessonCreate, instructor_id: int
    ):
        """Create a lesson. Course must be owned by instructor and module must exist."""
        course = await self._get_course_or_404(course_id)
        await self._verify_ownership(course, instructor_id, "add lessons to")
        await self._get_module_or_404(module_id, course_id)
        return await lesson_repository.create_lesson(self.db, lesson_data, module_id)

    async def list_lessons(self, course_id: int, module_id: int) -> List:
        """List all lessons in a module. Module must belong to the given course."""
        await self._get_module_or_404(module_id, course_id)
        return await lesson_repository.get_lessons_by_module(self.db, module_id)

    async def get_lesson(self, course_id: int, module_id: int, lesson_id: int):
        """Get a single lesson. Must belong to the given module."""
        return await self._get_lesson_or_404(lesson_id, module_id)

    async def update_lesson(
        self,
        course_id: int,
        module_id: int,
        lesson_id: int,
        lesson_data: LessonUpdate,
        instructor_id: int
    ):
        """Update a lesson. Course must be owned by instructor and lesson must exist."""
        course = await self._get_course_or_404(course_id)
        await self._verify_ownership(course, instructor_id, "update lessons in")
        lesson = await self._get_lesson_or_404(lesson_id, module_id)
        return await lesson_repository.update_lesson(self.db, lesson, lesson_data)

    async def delete_lesson(
        self, course_id: int, module_id: int, lesson_id: int, instructor_id: int
    ) -> None:
        """Delete a lesson. Course must be owned by instructor and lesson must exist."""
        course = await self._get_course_or_404(course_id)
        await self._verify_ownership(course, instructor_id, "delete lessons from")
        lesson = await self._get_lesson_or_404(lesson_id, module_id)
        await lesson_repository.delete_lesson(self.db, lesson)
