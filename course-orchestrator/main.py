"""
Course Orchestrator — Temporal Worker Entry Point

Standalone worker process. No HTTP server, no DB.
Connects to Temporal and listens on "course-publishing" task queue.
"""
import asyncio
import logging

from temporalio.client import Client
from temporalio.worker import Worker

from core.config import get_settings
from workflows.course_workflow import CoursePublishingWorkflow
from activities.course_activities import (
    validate_course_content,
    update_course_status,
    chunk_course_content,
    generate_embeddings,
    publish_course_event,
    update_cache,
    compensate_course_status,
    compensate_cache,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

TASK_QUEUE = "course-publishing"


async def main():
    settings = get_settings()
    logger.info(f"Connecting to Temporal at {settings.temporal_host}")

    client = await Client.connect(settings.temporal_host)

    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[CoursePublishingWorkflow],
        activities=[
            validate_course_content,
            update_course_status,
            chunk_course_content,
            generate_embeddings,
            publish_course_event,
            update_cache,
            compensate_course_status,
            compensate_cache,
        ],
    )

    logger.info(f"Course orchestrator worker started on task queue: {TASK_QUEUE}")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
