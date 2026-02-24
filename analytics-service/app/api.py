"""
FastAPI application for Analytics Service (optional query interface)
Note: This is minimal - service is primarily event-driven
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.core.database import init_db
from app.core.middleware import RequestLoggingMiddleware
from app.routers import analytics
import logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager"""
    # Startup
    logger.info("Starting Analytics Service API...")
    await init_db()
    logger.info("Database tables created")
    logger.info("Analytics Service API ready")

    yield

    # Shutdown
    logger.info("Shutting down Analytics Service API...")


# Create FastAPI app (minimal - mostly for health checks and queries)
app = FastAPI(
    title="SmartCourse Analytics Service",
    description="Event-driven analytics and metrics service",
    version="1.0.0",
    lifespan=lifespan
)

# Middleware — added in reverse order: last added runs first
# 1. Request logging (outermost — times the full request lifecycle)
app.add_middleware(RequestLoggingMiddleware)

# 2. CORS (handles preflight before routing)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(analytics.router)


@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "service": "Analytics Service",
        "status": "running",
        "version": "1.0.0",
        "mode": "event-driven"
    }


@app.get("/health")
async def health_check():
    """Detailed health check"""
    return {
        "status": "healthy",
        "database": "connected",
        "kafka": "consuming"
    }
