"""
Course Publishing Workflow — Temporal Workflow Definition

Implements Saga pattern with compensation for course publishing.
Workflows are orchestrators: they delegate ALL I/O to activities.
Activities communicate with Course Service via HTTP only.
"""
from temporalio import workflow
from temporalio.common import RetryPolicy
from dataclasses import dataclass
from typing import List, Optional
from datetime import timedelta

with workflow.unsafe.imports_passed_through():
    from activities.course_activities import (
        validate_course_content,
        update_course_status,
        chunk_course_content,
        generate_embeddings,
        publish_course_event,
        update_cache,
        compensate_course_status,
        compensate_cache,
        ValidationResult,
        ChunkResult,
        EmbeddingResult,
    )


@dataclass
class PublishingWorkflowInput:
    course_id: int
    instructor_id: int


@dataclass
class PublishingWorkflowResult:
    success: bool
    course_id: int
    status: str
    errors: List[str]
    module_count: int = 0
    lesson_count: int = 0


@workflow.defn
class CoursePublishingWorkflow:
    """
    Course Publishing Workflow with Saga Compensation Pattern.

    Steps:
    1. Validate course content (HTTP → Course Service)
    2. Update status to PUBLISHING (HTTP → Course Service)
    3. Chunk content (placeholder Week 3)
    4. Generate embeddings (placeholder Week 3)
    5. Publish Kafka event (HTTP → Course Service)
    6. Refresh cache (HTTP → Course Service)
    7. Update status to READY (HTTP → Course Service)

    On failure: compensate in reverse order via HTTP calls.
    """

    def __init__(self):
        self.executed_steps: List[str] = []
        self.original_status: str = "DRAFT"
        self.course_data: Optional[dict] = None

    @workflow.run
    async def run(self, input: PublishingWorkflowInput) -> PublishingWorkflowResult:
        workflow.logger.info(
            f"Starting course publishing workflow for course_id={input.course_id}"
        )

        errors: List[str] = []

        try:
            # Step 1: Validate course content
            workflow.logger.info("Step 1: Validating course content")
            validation: ValidationResult = await workflow.execute_activity(
                validate_course_content,
                input.course_id,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )

            if not validation.is_valid:
                workflow.logger.error(f"Validation failed: {validation.message}")
                return PublishingWorkflowResult(
                    success=False,
                    course_id=input.course_id,
                    status="DRAFT",
                    errors=[f"Validation failed: {validation.message}"],
                    module_count=validation.module_count,
                    lesson_count=validation.lesson_count
                )

            workflow.logger.info(
                f"Validation passed: {validation.module_count} modules, "
                f"{validation.lesson_count} lessons"
            )

            # Step 2: Update status to PUBLISHING
            workflow.logger.info("Step 2: Updating status to PUBLISHING")
            self.course_data = await workflow.execute_activity(
                update_course_status,
                args=[input.course_id, "PUBLISHING", workflow.info().workflow_id, None],
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )
            self.executed_steps.append("update_status_publishing")

            # Step 3: Chunk content (placeholder)
            workflow.logger.info("Step 3: Chunking course content (placeholder)")
            chunk_result: ChunkResult = await workflow.execute_activity(
                chunk_course_content,
                input.course_id,
                start_to_close_timeout=timedelta(seconds=60),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )
            self.executed_steps.append("chunk_content")

            # Step 4: Generate embeddings (placeholder)
            workflow.logger.info("Step 4: Generating embeddings (placeholder)")
            embedding_result: EmbeddingResult = await workflow.execute_activity(
                generate_embeddings,
                chunk_result.chunks,
                start_to_close_timeout=timedelta(seconds=120),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )
            self.executed_steps.append("generate_embeddings")

            # Step 5: Publish Kafka event via Course Service
            workflow.logger.info("Step 5: Publishing course.published event")
            published_at = workflow.now().isoformat()

            event_published: bool = await workflow.execute_activity(
                publish_course_event,
                args=[
                    input.course_id,
                    input.instructor_id,
                    self.course_data.get("title", ""),
                    "READY",
                    published_at
                ],
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )
            self.executed_steps.append("publish_event")

            # Step 6: Refresh cache
            workflow.logger.info("Step 6: Refreshing cache")
            await workflow.execute_activity(
                update_cache,
                input.course_id,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )
            self.executed_steps.append("update_cache")

            # Step 7: Update status to READY
            workflow.logger.info("Step 7: Updating status to READY")
            await workflow.execute_activity(
                update_course_status,
                args=[input.course_id, "READY", workflow.info().workflow_id, published_at],
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )
            self.executed_steps.append("update_status_ready")

            workflow.logger.info(
                f"Course publishing completed successfully for course_id={input.course_id}"
            )

            return PublishingWorkflowResult(
                success=True,
                course_id=input.course_id,
                status="READY",
                errors=[],
                module_count=validation.module_count,
                lesson_count=validation.lesson_count
            )

        except Exception as e:
            workflow.logger.error(f"Workflow failed: {e}")
            errors.append(str(e))
            await self._compensate(input.course_id)

            return PublishingWorkflowResult(
                success=False,
                course_id=input.course_id,
                status="DRAFT",
                errors=errors
            )

    async def _compensate(self, course_id: int):
        """Rollback executed steps in reverse order via HTTP calls."""
        workflow.logger.warning(f"Compensating for course_id={course_id}")

        for step in reversed(self.executed_steps):
            try:
                if step == "update_status_ready":
                    await workflow.execute_activity(
                        compensate_course_status,
                        args=[course_id, "PUBLISHING"],
                        start_to_close_timeout=timedelta(seconds=30)
                    )
                elif step == "update_cache":
                    await workflow.execute_activity(
                        compensate_cache,
                        course_id,
                        start_to_close_timeout=timedelta(seconds=30)
                    )
                elif step == "publish_event":
                    workflow.logger.info("publish_event compensation: events are immutable")
                elif step in ("generate_embeddings", "chunk_content"):
                    workflow.logger.info(f"{step} compensation: placeholder")
                elif step == "update_status_publishing":
                    await workflow.execute_activity(
                        compensate_course_status,
                        args=[course_id, self.original_status],
                        start_to_close_timeout=timedelta(seconds=30)
                    )
            except Exception as e:
                workflow.logger.error(f"Compensation failed for {step}: {e}")

        workflow.logger.warning(f"Compensation complete for course_id={course_id}")
