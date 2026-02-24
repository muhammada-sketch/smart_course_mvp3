"""
Analytics Service - Business logic layer

Architecture:
    Router (thin wrapper) → AnalyticsService (business logic) → CRUD (data access)
"""
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.repository import analytics as analytics_crud
from app.schemas.analytics import (
    UserStatsOut,
    CourseStatsOut,
    EnrollmentStatsOut,
    CompletionStatsOut,
    CoursePopularityOut,
    OverviewStats
)


class AnalyticsService:
    """
    Business logic for analytics queries.
    Holds db internally — routers never interact with db or CRUD directly.

    Architecture:
        Router (thin wrapper) → AnalyticsService (business logic) → CRUD (data access)
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_overview(self) -> OverviewStats:
        """Aggregate all top-level metrics into a single overview response."""
        user_stats = await analytics_crud.get_or_create_user_stats(self.db)
        course_stats = await analytics_crud.get_or_create_course_stats(self.db)
        completion_stats = await analytics_crud.get_or_create_completion_stats(self.db)
        popular_courses = await analytics_crud.get_popular_courses(self.db, limit=5)

        return OverviewStats(
            user_stats=UserStatsOut.model_validate(user_stats),
            course_stats=CourseStatsOut.model_validate(course_stats),
            completion_stats=CompletionStatsOut.model_validate(completion_stats),
            popular_courses=[CoursePopularityOut.model_validate(c) for c in popular_courses]
        )

    async def get_enrollment_trends(self, days: int) -> List[EnrollmentStatsOut]:
        """Return daily enrollment stats for the last N days."""
        trends = await analytics_crud.get_enrollment_trends(self.db, days=days)
        return [EnrollmentStatsOut.model_validate(t) for t in trends]

    async def get_popular_courses(self, limit: int) -> List[CoursePopularityOut]:
        """Return the most popular courses by enrollment count."""
        courses = await analytics_crud.get_popular_courses(self.db, limit=limit)
        return [CoursePopularityOut.model_validate(c) for c in courses]

    async def get_completion_rate(self) -> CompletionStatsOut:
        """Return overall enrollment completion statistics."""
        stats = await analytics_crud.get_or_create_completion_stats(self.db)
        return CompletionStatsOut.model_validate(stats)

    async def get_user_stats(self) -> UserStatsOut:
        """Return user count statistics broken down by role."""
        stats = await analytics_crud.get_or_create_user_stats(self.db)
        return UserStatsOut.model_validate(stats)

    async def get_course_stats(self) -> CourseStatsOut:
        """Return course count statistics."""
        stats = await analytics_crud.get_or_create_course_stats(self.db)
        return CourseStatsOut.model_validate(stats)
