"""
Analytics API endpoints
Architecture:
    Router (HTTP handling) → AnalyticsService (business logic) → CRUD (data access)
"""
from fastapi import APIRouter, Depends
from typing import List

from app.dependencies import get_current_admin, get_analytics_service
from app.services.analytics_service import AnalyticsService
from app.schemas.analytics import (
    UserStatsOut,
    CourseStatsOut,
    EnrollmentStatsOut,
    CompletionStatsOut,
    CoursePopularityOut,
    OverviewStats
)

router = APIRouter(prefix="/analytics", tags=["analytics"])

# ── RBAC enforcement via Depends() ────────────────────────────────
# get_current_admin → admin role only (all analytics endpoints are admin-only)

# RBAC: admin only
@router.get("/overview", response_model=OverviewStats)
async def get_overview(
    current_user: dict = Depends(get_current_admin),
    service: AnalyticsService = Depends(get_analytics_service)
):
    """Get overview of all metrics"""
    return await service.get_overview()


# RBAC: admin only
@router.get("/enrollments/trends", response_model=List[EnrollmentStatsOut])
async def get_enrollment_trends(
    days: int = 30,
    current_user: dict = Depends(get_current_admin),
    service: AnalyticsService = Depends(get_analytics_service)
):
    """Get enrollment trends over time"""
    return await service.get_enrollment_trends(days)


# RBAC: admin only
@router.get("/courses/popular", response_model=List[CoursePopularityOut])
async def get_popular_courses(
    limit: int = 10,
    current_user: dict = Depends(get_current_admin),
    service: AnalyticsService = Depends(get_analytics_service)
):
    """Get most popular courses"""
    return await service.get_popular_courses(limit)


# RBAC: admin only
@router.get("/completion-rate", response_model=CompletionStatsOut)
async def get_completion_rate(
    current_user: dict = Depends(get_current_admin),
    service: AnalyticsService = Depends(get_analytics_service)
):
    """Get completion rate statistics"""
    return await service.get_completion_rate()


# RBAC: admin only
@router.get("/users/stats", response_model=UserStatsOut)
async def get_user_stats(
    current_user: dict = Depends(get_current_admin),
    service: AnalyticsService = Depends(get_analytics_service)
):
    """Get user statistics"""
    return await service.get_user_stats()


# RBAC: admin only
@router.get("/courses/stats", response_model=CourseStatsOut)
async def get_course_stats(
    current_user: dict = Depends(get_current_admin),
    service: AnalyticsService = Depends(get_analytics_service)
):
    """Get course statistics"""
    return await service.get_course_stats()
