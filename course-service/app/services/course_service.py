"""
Course Service - Business logic layer

Responsibilities:
- Course CRUD with write-through cache orchestration
- Ownership enforcement
- Publish workflow triggering + Kafka event emission

Architecture:
    Router (thin wrapper) → CourseService (business logic)
        → course_repository (Postgres)
        → course_cache      (Redis)
        → publishing        (Temporal)
        → events            (Kafka)
"""
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.repository import course_repository, module_repository, lesson_repository
from app.repository import course_cache
from app.models.course import CourseStatus
from app.schemas.course import CourseCreate, CourseUpdate, CourseOut, PublishResponse
from typing import Optional
from app.services.publishing import start_publishing_workflow
from app.services.events import emit_course_published
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class CourseService:
    """
    Business logic for course management.
    Holds db internally — routers never interact with db or cache directly.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_course(self, course_data: CourseCreate, instructor_id: int):
        """
        Create a new course and immediately populate the cache (write-through).
        """
        course = await course_repository.create_course(self.db, course_data, instructor_id)
        await course_cache.set_cached_course(course.id, course)
        logger.info(f"Course {course.id} created by instructor {instructor_id}")
        return course

    async def get_course(self, course_id: int):
        """
        Return course from cache if available, otherwise fetch from DB and populate cache.
        """
        cached = await course_cache.get_cached_course(course_id)
        if cached:
            return cached

        course = await course_repository.get_course_by_id(self.db, course_id)
        if not course:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Course not found"
            )

        await course_cache.set_cached_course(course_id, course)
        return course

    async def list_courses(
        self, skip: int, limit: int, my_courses: bool, user_id: int,
        search: Optional[str] = None
    ) -> List:
        """
        List courses. Supports title search and my_courses filter.
        """
        instructor_id = user_id if my_courses else None
        return await course_repository.get_courses(self.db, skip, limit, instructor_id, search)

    async def update_course(self, course_id: int, course_data: CourseUpdate, instructor_id: int):
        """
        Update course fields.
        Business rules:
          - Course must exist.
          - Only the owning instructor can update.
          - Write-through: update cache alongside DB.
        """
        course = await course_repository.get_course_by_id(self.db, course_id)
        if not course:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Course not found"
            )
        if course.instructor_id != instructor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only update your own courses"
            )

        updated_course = await course_repository.update_course(self.db, course, course_data)
        await course_cache.set_cached_course(course_id, updated_course)
        return updated_course

    async def publish_course(self, course_id: int, instructor_id: int) -> PublishResponse:
        """
        Initiate course publishing via Temporal workflow.
        Business rules:
          - Course must exist and belong to the instructor.
          - Cannot publish if already PUBLISHING or READY.
          - Updates status to PUBLISHING + emits Kafka event.
        """
        course = await course_repository.get_course_by_id(self.db, course_id)
        if not course:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Course not found"
            )
        if course.instructor_id != instructor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only publish your own courses"
            )
        if course.status == CourseStatus.PUBLISHING:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Course is already being published"
            )
        if course.status == CourseStatus.READY:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Course is already published"
            )

        try:
            workflow_id = await start_publishing_workflow(course_id, instructor_id)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to start publishing workflow: {str(e)}"
            )

        updated_course = await course_repository.update_course_status(
            self.db, course, CourseStatus.PUBLISHING, workflow_id
        )
        await course_cache.set_cached_course(course_id, updated_course)

        # Kafka event is emitted by the orchestrator via POST /internal/courses/{id}/publish-event
        logger.info(f"Course {course_id} publishing initiated, workflow={workflow_id}")

        return PublishResponse(
            message="Course publishing initiated",
            course_id=course_id,
            workflow_id=workflow_id,
            status=updated_course.status
        )

    async def delete_course(self, course_id: int, instructor_id: int) -> None:
        """
        Delete course and invalidate cache.
        Business rules:
          - Course must exist.
          - Only the owning instructor can delete.
        """
        course = await course_repository.get_course_by_id(self.db, course_id)
        if not course:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Course not found"
            )
        if course.instructor_id != instructor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only delete your own courses"
            )

        await course_repository.delete_course(self.db, course)
        await course_cache.invalidate_course(course_id)
        logger.info(f"Course {course_id} deleted by instructor {instructor_id}")

    # ── Internal methods (called by /internal/* endpoints) ──────────────────

    async def validate_for_publishing(self, course_id: int) -> dict:
        """
        Validate course has at least one module and one lesson.
        Business rule for Step 1 of the publishing saga.
        """
        course = await course_repository.get_course_by_id(self.db, course_id)
        if not course:
            return {"is_valid": False, "message": f"Course {course_id} not found",
                    "module_count": 0, "lesson_count": 0}

        modules = await module_repository.get_modules_by_course(self.db, course_id)
        if not modules:
            return {"is_valid": False, "message": "Course must have at least one module before publishing",
                    "module_count": 0, "lesson_count": 0}

        lesson_count = 0
        for module in modules:
            lessons = await lesson_repository.get_lessons_by_module(self.db, module.id)
            lesson_count += len(lessons)

        if lesson_count == 0:
            return {"is_valid": False, "message": "Course must have at least one lesson before publishing",
                    "module_count": len(modules), "lesson_count": 0}

        return {"is_valid": True,
                "message": f"Course is valid: {len(modules)} modules, {lesson_count} lessons",
                "module_count": len(modules), "lesson_count": lesson_count}

    async def update_publishing_status(
        self, course_id: int, new_status: str,
        workflow_id: Optional[str] = None,
        published_at: Optional[str] = None
    ) -> dict:
        """
        Update course status during the publishing saga (Steps 2, 7, and compensation).
        Keeps DB and Redis cache in sync.
        """
        course = await course_repository.get_course_by_id(self.db, course_id)
        if not course:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail=f"Course {course_id} not found")

        try:
            course.status = CourseStatus(new_status)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail=f"Invalid status: {new_status}")

        if workflow_id:
            course.workflow_id = workflow_id
        if published_at:
            course.published_at = datetime.fromisoformat(published_at)

        await self.db.commit()
        await self.db.refresh(course)
        await course_cache.set_cached_course(course_id, course)
        logger.info(f"Course {course_id} status updated to {new_status} by orchestrator")
        return course_cache.course_to_cache_dict(course)

    async def emit_publish_event(
        self, course_id: int, instructor_id: int,
        title: str, pub_status: str, published_at: str
    ) -> dict:
        """
        Emit course.published Kafka event. Called by orchestrator in Step 5.
        """
        await emit_course_published(
            course_id=course_id,
            instructor_id=instructor_id,
            title=title,
            status=pub_status,
            published_at=datetime.fromisoformat(published_at)
        )
        logger.info(f"Course {course_id} publish event emitted via orchestrator")
        return {"success": True, "course_id": course_id}

    async def refresh_cache(self, course_id: int) -> dict:
        """
        Re-read course from DB and overwrite Redis entry.
        Called by orchestrator in Step 6 after status is set to READY.
        """
        course = await course_repository.get_course_by_id(self.db, course_id)
        if not course:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail=f"Course {course_id} not found")
        await course_cache.set_cached_course(course_id, course)
        logger.info(f"Cache refreshed for course {course_id}")
        return {"success": True, "course_id": course_id}

    async def get_enrollment_info(self, course_id: int) -> dict:
        """
        Return enrollment constraints for a course.
        Called by enrollment-service before creating an enrollment.
        """
        course = await course_repository.get_course_by_id(self.db, course_id)
        if not course:
            return {"exists": False, "status": None,
                    "enrollment_limit": None, "prerequisite_course_ids": []}
        return {
            "exists": True,
            "status": course.status.value,
            "enrollment_limit": course.enrollment_limit,
            "prerequisite_course_ids": course.prerequisite_course_ids or []
        }

    async def invalidate_cache(self, course_id: int) -> dict:
        """
        Delete course from Redis. Called by orchestrator during compensation rollback.
        """
        await course_cache.invalidate_course(course_id)
        logger.info(f"Cache invalidated for course {course_id}")
        return {"success": True, "course_id": course_id}
