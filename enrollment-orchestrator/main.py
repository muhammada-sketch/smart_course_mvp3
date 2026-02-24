"""
Enrollment Orchestrator — Temporal Worker Entry Point

Standalone worker process. No HTTP server, no DB.
Connects to Temporal and listens on "enrollment-processing" task queue.
"""
import asyncio
import logging

from temporalio.client import Client
from temporalio.worker import Worker

from core.config import get_settings
from workflows.enrollment_workflow import EnrollmentProcessingWorkflow
from activities.enrollment_activities import (
    validate_enrollment,
    check_prerequisites,
    check_capacity,
    initialize_progress,
    emit_enrollment_event,
    send_notification,
    compensate_enrollment_status,
    compensate_progress,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

TASK_QUEUE = "enrollment-processing"


async def main():
    settings = get_settings()
    logger.info(f"Connecting to Temporal at {settings.temporal_host}")

    client = await Client.connect(settings.temporal_host)

    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[EnrollmentProcessingWorkflow],
        activities=[
            validate_enrollment,
            check_prerequisites,
            check_capacity,
            initialize_progress,
            emit_enrollment_event,
            send_notification,
            compensate_enrollment_status,
            compensate_progress,
        ],
    )

    logger.info(f"Enrollment orchestrator worker started on task queue: {TASK_QUEUE}")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
