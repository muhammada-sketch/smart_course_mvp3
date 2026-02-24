"""
Module Service - Business logic layer

Responsibilities:
- Module CRUD within a course
- Course existence and ownership enforcement

Architecture:
    Router (thin wrapper) → ModuleService (business logic)
        → course_repository (ownership checks)
        → module_repository (module data access)
"""
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.repository import course_repository
from app.repository import module_repository
from app.schemas.module import ModuleCreate, ModuleUpdate
import logging

logger = logging.getLogger(__name__)


class ModuleService:
    """
    Business logic for module management.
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

    async def create_module(self, course_id: int, module_data: ModuleCreate, instructor_id: int):
        """Create a module. Course must exist and belong to the instructor."""
        course = await self._get_course_or_404(course_id)
        await self._verify_ownership(course, instructor_id, "add modules to")
        return await module_repository.create_module(self.db, module_data, course_id)

    async def list_modules(self, course_id: int) -> List:
        """List all modules for a course. Course must exist."""
        await self._get_course_or_404(course_id)
        return await module_repository.get_modules_by_course(self.db, course_id)

    async def get_module(self, course_id: int, module_id: int):
        """Get a single module. Must belong to the given course."""
        return await self._get_module_or_404(module_id, course_id)

    async def update_module(
        self, course_id: int, module_id: int, module_data: ModuleUpdate, instructor_id: int
    ):
        """Update a module. Course must exist and belong to the instructor."""
        course = await self._get_course_or_404(course_id)
        await self._verify_ownership(course, instructor_id, "update modules in")
        module = await self._get_module_or_404(module_id, course_id)
        return await module_repository.update_module(self.db, module, module_data)

    async def delete_module(self, course_id: int, module_id: int, instructor_id: int) -> None:
        """Delete a module. Course must exist and belong to the instructor."""
        course = await self._get_course_or_404(course_id)
        await self._verify_ownership(course, instructor_id, "delete modules from")
        module = await self._get_module_or_404(module_id, course_id)
        await module_repository.delete_module(self.db, module)
