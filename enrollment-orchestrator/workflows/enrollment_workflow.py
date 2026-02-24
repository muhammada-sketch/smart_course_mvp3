"""
Enrollment Processing Workflow — Temporal Workflow Definition

Implements Saga pattern with compensation for enrollment processing.
Workflows are orchestrators: they delegate ALL I/O to activities.
Activities communicate with Enrollment Service via HTTP only.
"""
from temporalio import workflow
from temporalio.common import RetryPolicy
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from datetime import timedelta

with workflow.unsafe.imports_passed_through():
    from activities.enrollment_activities import (
        validate_enrollment,
        check_prerequisites,
        check_capacity,
        initialize_progress,
        emit_enrollment_event,
        send_notification,
        compensate_enrollment_status,
        compensate_progress,
        EnrollmentValidation,
    )


@dataclass
class EnrollmentWorkflowInput:
    enrollment_id: int
    user_id: int
    course_id: int


@dataclass
class EnrollmentWorkflowResult:
    success: bool
    enrollment_id: int
    status: str
    errors: List[str]
    progress_initialized: bool = False


@workflow.defn
class EnrollmentProcessingWorkflow:
    """
    Enrollment Processing Workflow with Saga Compensation Pattern.

    Steps:
    1. Validate enrollment exists (HTTP → Enrollment Service)
    2. Check prerequisites (placeholder Week 3)
    3. Check course capacity (placeholder Week 3)
    4. Initialize progress records (HTTP → Enrollment Service)
    5. Emit enrollment.created event (HTTP → Enrollment Service)
    6. Send notification (placeholder Week 3)

    On failure: compensate in reverse order via HTTP calls.
    """

    def __init__(self):
        self.executed_steps: List[str] = []
        self.enrollment_data: Optional[Dict[str, Any]] = None

    @workflow.run
    async def run(self, input: EnrollmentWorkflowInput) -> EnrollmentWorkflowResult:
        workflow.logger.info(
            f"Starting enrollment workflow for enrollment_id={input.enrollment_id}"
        )

        errors: List[str] = []

        try:
            # Step 1: Validate enrollment
            workflow.logger.info("Step 1: Validating enrollment")
            validation: EnrollmentValidation = await workflow.execute_activity(
                validate_enrollment,
                input.enrollment_id,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=5,
                    backoff_coefficient=2.0
                )
            )

            if not validation.is_valid:
                workflow.logger.error(f"Validation failed: {validation.message}")
                return EnrollmentWorkflowResult(
                    success=False,
                    enrollment_id=input.enrollment_id,
                    status="VALIDATION_FAILED",
                    errors=[f"Validation failed: {validation.message}"]
                )

            self.enrollment_data = validation.enrollment_data
            workflow.logger.info("Enrollment validated successfully")

            # Step 2: Check prerequisites (placeholder)
            workflow.logger.info("Step 2: Checking prerequisites (placeholder)")
            prerequisites_met: bool = await workflow.execute_activity(
                check_prerequisites,
                args=[input.user_id, input.course_id],
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )

            if not prerequisites_met:
                return EnrollmentWorkflowResult(
                    success=False,
                    enrollment_id=input.enrollment_id,
                    status="PREREQUISITES_NOT_MET",
                    errors=["User does not meet course prerequisites"]
                )

            self.executed_steps.append("check_prerequisites")

            # Step 3: Check capacity (placeholder)
            workflow.logger.info("Step 3: Checking course capacity (placeholder)")
            has_capacity: bool = await workflow.execute_activity(
                check_capacity,
                input.course_id,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )

            if not has_capacity:
                return EnrollmentWorkflowResult(
                    success=False,
                    enrollment_id=input.enrollment_id,
                    status="COURSE_FULL",
                    errors=["Course has reached maximum enrollment capacity"]
                )

            self.executed_steps.append("check_capacity")

            # Step 4: Initialize progress records
            workflow.logger.info("Step 4: Initializing progress records")
            progress_result: Dict[str, Any] = await workflow.execute_activity(
                initialize_progress,
                args=[input.enrollment_id, input.course_id],
                start_to_close_timeout=timedelta(seconds=60),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=5,
                    backoff_coefficient=2.0
                )
            )
            self.executed_steps.append("initialize_progress")
            workflow.logger.info(
                f"Progress initialized: {progress_result.get('progress_count', 0)} records"
            )

            # Step 5: Emit enrollment.created event
            workflow.logger.info("Step 5: Emitting enrollment.created event")
            event_emitted: bool = await workflow.execute_activity(
                emit_enrollment_event,
                args=[
                    input.enrollment_id,
                    input.user_id,
                    input.course_id,
                    self.enrollment_data["enrolled_at"]
                ],
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=5,
                    backoff_coefficient=2.0
                )
            )
            self.executed_steps.append("emit_event")

            if event_emitted:
                workflow.logger.info("Event emitted successfully")
            else:
                workflow.logger.warning("Event emission failed (non-blocking)")

            # Step 6: Send notification (placeholder)
            workflow.logger.info("Step 6: Sending notification (placeholder)")
            notification_sent: bool = await workflow.execute_activity(
                send_notification,
                args=[input.user_id, input.course_id, input.enrollment_id],
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=1),
                    maximum_attempts=3,
                    backoff_coefficient=2.0
                )
            )
            self.executed_steps.append("send_notification")

            if notification_sent:
                workflow.logger.info("Notification sent successfully")
            else:
                workflow.logger.warning("Notification failed (non-blocking)")

            workflow.logger.info(
                f"Enrollment workflow completed successfully for "
                f"enrollment_id={input.enrollment_id}"
            )

            return EnrollmentWorkflowResult(
                success=True,
                enrollment_id=input.enrollment_id,
                status="ENROLLED",
                errors=[],
                progress_initialized=progress_result.get("initialized", False)
            )

        except Exception as e:
            workflow.logger.error(f"Workflow failed: {e}")
            errors.append(str(e))
            await self._compensate(input.enrollment_id)

            return EnrollmentWorkflowResult(
                success=False,
                enrollment_id=input.enrollment_id,
                status="FAILED",
                errors=errors
            )

    async def _compensate(self, enrollment_id: int):
        """Rollback executed steps in reverse order via HTTP calls."""
        workflow.logger.warning(f"Compensating for enrollment_id={enrollment_id}")

        for step in reversed(self.executed_steps):
            try:
                if step == "send_notification":
                    workflow.logger.info("send_notification compensation: no action needed")

                elif step == "emit_event":
                    workflow.logger.info("emit_event compensation: events are immutable")

                elif step == "initialize_progress":
                    workflow.logger.info("Compensating: deleting progress records")
                    await workflow.execute_activity(
                        compensate_progress,
                        enrollment_id,
                        start_to_close_timeout=timedelta(seconds=30)
                    )

                elif step in ("check_capacity", "check_prerequisites"):
                    workflow.logger.info(f"{step} compensation: read-only, no action")

            except Exception as e:
                workflow.logger.error(f"Compensation failed for {step}: {e}")

        # Final compensation: mark enrollment as failed
        try:
            workflow.logger.info("Final compensation: marking enrollment as failed")
            await workflow.execute_activity(
                compensate_enrollment_status,
                enrollment_id,
                start_to_close_timeout=timedelta(seconds=30)
            )
        except Exception as e:
            workflow.logger.error(f"Final compensation failed: {e}")

        workflow.logger.warning(f"Compensation complete for enrollment_id={enrollment_id}")
