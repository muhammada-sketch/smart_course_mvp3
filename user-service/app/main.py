"""
Main FastAPI application for User Service
Aligned with SmartCourse assignment - Week 1: Service Foundations

Responsibilities:
- User registration and authentication
- Role management (student/instructor/admin)
- User metadata exposure to other services
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

import logging

from app.core.config import get_settings
from app.core.middleware import RequestLoggingMiddleware
from app.core.kafka import init_kafka_producer, close_kafka_producer
from app.database import init_db
from app.routers import auth, users

settings = get_settings()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager
    Initializes database on startup
    """
    # Startup: Create database tables and connect Kafka producer
    await init_db()
    try:
        await init_kafka_producer()
        logger.info("Kafka producer initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Kafka producer: {e}")
        logger.warning("Service will continue without event publishing")
    yield
    # Shutdown: Stop Kafka producer
    await close_kafka_producer()


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    description="User Service for SmartCourse - Authentication, roles, and user management",
    version="1.0.0",
    lifespan=lifespan,
)

# Middleware — added in reverse order: last added runs first
# 1. Request logging (outermost — times the full request lifecycle)
app.add_middleware(RequestLoggingMiddleware)

# 2. CORS (handles preflight before routing)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router)
app.include_router(users.router)


@app.get("/", tags=["Health"])
async def root():
    """
    Root endpoint - health check
    """
    return {
        "service": "SmartCourse User Service",
        "status": "healthy",
        "version": "1.0.0"
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """
    Health check endpoint for monitoring
    """
    return {"status": "ok"}
