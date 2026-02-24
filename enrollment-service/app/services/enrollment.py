"""
Enrollment Service - Business logic layer
Aligned with SmartCourse architecture: Router → Service → Repository (CRUD)

EnrollmentService holds db internally; routers never touch db directly.
Temporal workflow client functions are kept at module level for use by the service.
"""
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from temporalio.client import Client

import httpx
from app.schemas.enrollment import EnrollmentCreate, EnrollmentOut, EnrollmentWithProgress, EnrollmentComplete
from app.schemas.progress import ProgressUpdate, ProgressOut
from app.repository import enrollment as enrollment_repo
from app.repository import progress as progress_repo
from app.models.enrollment import EnrollmentStatus
from app.services.events import emit_enrollment_created, emit_progress_updated
from datetime import datetime
from app.core.config import get_settings
import logging

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Temporal client (module-level, shared)
# ─────────────────────────────────────────────

temporal_client: Optional[Client] = None


async def get_temporal_client() -> Client:
    """Get or create Temporal client"""
    global temporal_client

    if temporal_client is None:
        try:
            settings = get_settings()
            temporal_client = await Client.connect(settings.temporal_host)
            logger.info(f"Connected to Temporal at {settings.temporal_host}")
        except Exception as e:
            logger.error(f"Failed to connect to Temporal: {e}")
            raise

    return temporal_client


async def start_enrollment_workflow(
    enrollment_id: int,
    user_id: int,
    course_id: int
) -> str:
    """
    Start enrollment processing workflow.
    Returns workflow ID.
    """
    try:
        client = await get_temporal_client()

        workflow_id = f"enroll-{enrollment_id}-{int(datetime.now().timestamp())}"

        # Start workflow by string name — enrollment-orchestrator registers it.
        # No import of workflow class needed (decoupled from orchestrator codebase).
        handle = await client.start_workflow(
            "EnrollmentProcessingWorkflow",
            args=[{"enrollment_id": enrollment_id, "user_id": user_id, "course_id": course_id}],
            id=workflow_id,
            task_queue="enrollment-processing"
        )

        logger.info(
            f"Started enrollment workflow {workflow_id} for enrollment {enrollment_id}"
        )
        return workflow_id

    except Exception as e:
        logger.error(f"Failed to start enrollment workflow: {e}")
        raise


async def close_temporal_client():
    """Close Temporal client connection"""
    global temporal_client
    if temporal_client:
        await temporal_client.close()
        temporal_client = None
        logger.info("Temporal client closed")


# ─────────────────────────────────────────────
# Service Layer
# ─────────────────────────────────────────────

class EnrollmentService:
    """
    Business logic for enrollments and progress.

    Holds db internally — routers inject this service via get_enrollment_service()
    and never interact with the database directly.

    Architecture:
        Router (thin wrapper) → EnrollmentService (business logic) → CRUD (data access)
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_enrollment(
        self,
        enrollment_data: EnrollmentCreate,
        user_id: int
    ) -> EnrollmentOut:
        """
        Enroll a student in a course.
        Idempotent: returns existing enrollment if already enrolled.
        Starts Temporal workflow — the orchestrator handles Kafka event emission.
        """
        course_id = enrollment_data.course_id

        # Business rule: one enrollment per user per course
        existing = await enrollment_repo.get_enrollment_by_user_and_course(
            self.db, user_id, course_id
        )
        if existing:
            logger.info(
                f"User {user_id} already enrolled in course {course_id}, "
                f"returning existing enrollment"
            )
            return existing

        # Validate course via Course Service: must exist, be READY, and have capacity
        await self._validate_course_for_enrollment(course_id, user_id)

        enrollment = await enrollment_repo.create_enrollment(
            db=self.db,
            enrollment_data=enrollment_data,
            user_id=user_id
        )

        try:
            workflow_id = await start_enrollment_workflow(
                enrollment_id=enrollment.id,
                user_id=user_id,
                course_id=course_id
            )
            # Only update workflow_id — status is already ENROLLED from creation
            enrollment.workflow_id = workflow_id
            await self.db.commit()
            await self.db.refresh(enrollment)
        except Exception as e:
            logger.warning(f"Failed to start workflow for enrollment {enrollment.id}: {e}")
            # Continue even if workflow fails — enrollment is recorded
            # Note: Kafka event emission is handled by the orchestrator workflow

        logger.info(f"User {user_id} enrolled in course {course_id}, enrollment_id={enrollment.id}")
        return enrollment

    async def _validate_course_for_enrollment(self, course_id: int, user_id: int) -> None:
        """
        Validate that a course can be enrolled in:
        - Course must exist in Course Service
        - Course must be in READY status (published)
        - Enrollment limit must not be exceeded (if set)
        - User must have completed all prerequisite courses (if any)
        """
        settings = get_settings()
        url = f"{settings.course_service_url}/internal/courses/{course_id}/enrollment-info"

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(url)
                response.raise_for_status()
                info = response.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"Course service returned error for course {course_id}: {e}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not verify course information. Please try again."
            )
        except httpx.RequestError as e:
            logger.error(f"Failed to reach course service for course {course_id}: {e}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Course service is unavailable. Please try again later."
            )

        if not info.get("exists"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Course {course_id} not found"
            )

        if info.get("status") != "READY":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Course is not available for enrollment (must be published)"
            )

        enrollment_limit = info.get("enrollment_limit")
        if enrollment_limit is not None:
            current_count = await enrollment_repo.count_course_enrollments(self.db, course_id)
            if current_count >= enrollment_limit:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Course enrollment limit of {enrollment_limit} has been reached"
                )

        prerequisite_ids = info.get("prerequisite_course_ids") or []
        if prerequisite_ids:
            for prereq_id in prerequisite_ids:
                prereq_enrollment = await enrollment_repo.get_enrollment_by_user_and_course(
                    self.db, user_id, prereq_id
                )
                if not prereq_enrollment or prereq_enrollment.status != EnrollmentStatus.COMPLETED:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Prerequisite course {prereq_id} must be completed before enrolling"
                    )

    async def list_user_enrollments(
        self,
        user_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List:
        """Return all enrollments for the current user."""
        return await enrollment_repo.get_user_enrollments(
            db=self.db,
            user_id=user_id,
            skip=skip,
            limit=limit
        )

    async def get_enrollment_with_progress(
        self,
        enrollment_id: int,
        current_user: dict
    ) -> EnrollmentWithProgress:
        """
        Return enrollment with progress details and completion percentage.
        Business rules:
          - Enrollment must exist.
          - Students can only view their own enrollments; admins/instructors can view any.
        """
        enrollment = await enrollment_repo.get_enrollment_by_id(self.db, enrollment_id)
        if not enrollment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Enrollment not found"
            )

        if current_user["role"] not in ["admin", "instructor"]:
            if enrollment.user_id != current_user["user_id"]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only view your own enrollments"
                )

        progress_records = await progress_repo.get_enrollment_progress(self.db, enrollment_id)
        total_lessons = len(progress_records)
        completed_lessons = sum(1 for p in progress_records if p.completed)
        completion_percentage = (
            (completed_lessons / total_lessons * 100) if total_lessons > 0 else 0.0
        )

        return EnrollmentWithProgress(
            enrollment=EnrollmentOut.model_validate(enrollment),
            progress=[
                {
                    "lesson_id": p.lesson_id,
                    "completed": p.completed,
                    "completed_at": p.completed_at
                }
                for p in progress_records
            ],
            total_lessons=total_lessons,
            completed_lessons=completed_lessons,
            completion_percentage=round(completion_percentage, 2)
        )

    async def update_lesson_progress(
        self,
        enrollment_id: int,
        lesson_id: int,
        progress_data: ProgressUpdate,
        user_id: int
    ):
        """
        Mark a lesson as complete for the authenticated student.
        Business rules:
          - Enrollment must exist and belong to the requesting user.
          - Transitions enrollment to IN_PROGRESS on first lesson completion.
          - Emits progress.updated Kafka event.
        """
        enrollment = await enrollment_repo.get_enrollment_by_id(self.db, enrollment_id)
        if not enrollment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Enrollment not found"
            )

        if enrollment.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only update your own progress"
            )

        progress = await progress_repo.get_progress_by_enrollment_and_lesson(
            self.db, enrollment_id, lesson_id
        )
        if not progress:
            progress = await progress_repo.create_progress_record(
                self.db, enrollment_id, lesson_id
            )

        if progress_data.completed and not progress.completed:
            progress = await progress_repo.mark_lesson_complete(self.db, progress)

            if enrollment.status == EnrollmentStatus.ENROLLED:
                await enrollment_repo.update_enrollment_status(
                    db=self.db,
                    enrollment=enrollment,
                    status=EnrollmentStatus.IN_PROGRESS
                )

            await emit_progress_updated(
                enrollment_id=enrollment_id,
                user_id=user_id,
                lesson_id=lesson_id,
                completed=True,
                completed_at=progress.completed_at
            )

            logger.info(
                f"User {user_id} completed lesson {lesson_id} in enrollment {enrollment_id}"
            )

        return progress

    async def complete_enrollment(
        self,
        enrollment_id: int,
        user_id: int
    ) -> EnrollmentComplete:
        """
        Mark an enrollment as completed.
        Business rules:
          - Enrollment must exist and belong to the requesting user.
          - Cannot complete an already-completed enrollment.
        """
        enrollment = await enrollment_repo.get_enrollment_by_id(self.db, enrollment_id)
        if not enrollment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Enrollment not found"
            )

        if enrollment.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only complete your own enrollments"
            )

        if enrollment.status == EnrollmentStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Enrollment is already completed"
            )

        enrollment = await enrollment_repo.update_enrollment_status(
            db=self.db,
            enrollment=enrollment,
            status=EnrollmentStatus.COMPLETED
        )

        logger.info(f"User {user_id} completed enrollment {enrollment_id}")

        return EnrollmentComplete(
            message="Enrollment completed successfully",
            enrollment_id=enrollment.id,
            status=enrollment.status,
            completed_at=enrollment.completed_at
        )

    # ── Internal methods (called by /internal/* endpoints) ──────────────────

    async def validate_enrollment(self, enrollment_id: int) -> dict:
        """
        Validate that enrollment exists and return its data.
        Called by enrollment-orchestrator in Step 1.
        """
        enrollment = await enrollment_repo.get_enrollment_by_id(self.db, enrollment_id)
        if not enrollment:
            return {
                "is_valid": False,
                "message": f"Enrollment {enrollment_id} not found",
                "enrollment_data": None
            }
        return {
            "is_valid": True,
            "message": "Enrollment is valid",
            "enrollment_data": {
                "enrollment_id": enrollment.id,
                "user_id": enrollment.user_id,
                "course_id": enrollment.course_id,
                "status": enrollment.status.value,
                "enrolled_at": enrollment.enrolled_at.isoformat()
            }
        }

    async def initialize_progress_records(self, enrollment_id: int, course_id: int) -> dict:
        """
        Initialize progress records for enrollment.
        Called by enrollment-orchestrator in Step 4.
        Phase 2 will fetch lesson IDs from Course Service; for now returns placeholder.
        """
        enrollment = await enrollment_repo.get_enrollment_by_id(self.db, enrollment_id)
        if not enrollment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Enrollment {enrollment_id} not found"
            )

        existing = await progress_repo.get_enrollment_progress(self.db, enrollment_id)
        if existing:
            logger.info(
                f"Progress already initialized for enrollment {enrollment_id}: "
                f"{len(existing)} records"
            )
            return {"enrollment_id": enrollment_id, "progress_count": len(existing), "initialized": True}

        # Phase 2: fetch lesson IDs from Course Service API
        logger.info(
            f"Progress initialization placeholder for enrollment {enrollment_id}. "
            "Phase 2 will implement full lesson fetching via Course Service API."
        )
        return {
            "enrollment_id": enrollment_id,
            "progress_count": 0,
            "initialized": True,
            "note": "Placeholder — Phase 2 will fetch lessons from Course Service API"
        }

    async def emit_enrollment_event(
        self, enrollment_id: int, user_id: int, course_id: int, enrolled_at: str
    ) -> dict:
        """
        Emit enrollment.created Kafka event.
        Called by enrollment-orchestrator in Step 5.
        """
        await emit_enrollment_created(
            enrollment_id=enrollment_id,
            user_id=user_id,
            course_id=course_id,
            enrolled_at=datetime.fromisoformat(enrolled_at)
        )
        logger.info(f"Enrollment {enrollment_id} event emitted via orchestrator")
        return {"success": True, "enrollment_id": enrollment_id}

    async def compensate_enrollment(self, enrollment_id: int) -> dict:
        """
        Compensation: clear workflow_id to signal failure.
        Called by enrollment-orchestrator during rollback.
        Note: No FAILED status in enum — we clear workflow_id to mark failure.
        """
        enrollment = await enrollment_repo.get_enrollment_by_id(self.db, enrollment_id)
        if not enrollment:
            logger.warning(f"Enrollment {enrollment_id} not found during compensation")
            return {"success": False, "enrollment_id": enrollment_id}

        enrollment.workflow_id = None
        await self.db.commit()
        logger.info(f"Enrollment {enrollment_id} compensated (workflow_id cleared)")
        return {"success": True, "enrollment_id": enrollment_id}

    async def delete_enrollment_progress(self, enrollment_id: int) -> dict:
        """
        Compensation: delete all progress records for this enrollment.
        Called by enrollment-orchestrator during rollback.
        """
        progress_records = await progress_repo.get_enrollment_progress(self.db, enrollment_id)
        count = len(progress_records)

        for record in progress_records:
            await self.db.delete(record)
        await self.db.commit()

        logger.info(f"Compensation: deleted {count} progress records for enrollment {enrollment_id}")
        return {"success": True, "enrollment_id": enrollment_id, "deleted_count": count}