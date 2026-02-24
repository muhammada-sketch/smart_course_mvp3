"""
Kafka producer for User Service
Emits user.registered events so analytics-service can track user stats.
"""
from aiokafka import AIOKafkaProducer
from typing import Optional
import json
import uuid
import logging
from datetime import datetime, timezone

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Global Kafka producer instance
kafka_producer: Optional[AIOKafkaProducer] = None


async def init_kafka_producer() -> AIOKafkaProducer:
    """
    Initialize Kafka producer.
    Called during application startup.
    """
    global kafka_producer

    try:
        kafka_producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            compression_type='gzip',
            acks='all',               # Wait for all replicas
            max_request_size=1048576, # 1MB max message size
        )
        await kafka_producer.start()
        logger.info(f"Kafka producer connected to {settings.kafka_bootstrap_servers}")
        return kafka_producer

    except Exception as e:
        logger.error(f"Failed to initialize Kafka producer: {e}")
        raise


async def close_kafka_producer():
    """Stop the Kafka producer on shutdown."""
    global kafka_producer
    if kafka_producer:
        await kafka_producer.stop()
        kafka_producer = None
        logger.info("Kafka producer stopped")


def get_kafka_producer() -> Optional[AIOKafkaProducer]:
    """Get the global Kafka producer instance."""
    return kafka_producer


async def emit_user_registered(user_id: int, email: str, role: str) -> None:
    """
    Emit a user.registered event.
    Called by AuthService after a new user is created.
    """
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": "user.registered",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": {
            "user_id": user_id,
            "email": email,
            "role": role,
        }
    }

    try:
        producer = get_kafka_producer()
        if producer is None:
            logger.warning("Kafka producer not initialized — skipping user.registered event")
            return
        await producer.send_and_wait(settings.kafka_topic_user_registered, event)
        logger.info(f"Emitted user.registered for user {user_id} (role={role})")
    except Exception as e:
        # Non-blocking: log and continue — registration still succeeds
        logger.error(f"Failed to emit user.registered event for user {user_id}: {e}")
