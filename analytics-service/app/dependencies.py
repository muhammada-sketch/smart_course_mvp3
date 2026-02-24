"""
Dependency injection for Analytics Service
JWT authentication shared with User Service

RBAC matrix:
    GET /analytics/*  → admin only (get_current_admin)
    All analytics endpoints expose platform-wide metrics — admin access only.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_token
from app.core.database import get_db
from app.services.analytics_service import AnalyticsService

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Validate JWT token and extract user info.
    Returns: dict with user_id, email, role
    """
    token = credentials.credentials
    payload = verify_token(token)

    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )

    user_id = payload.get("user_id")
    email = payload.get("email")
    role = payload.get("role")

    if not user_id or not email or not role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload"
        )

    return {"user_id": user_id, "email": email, "role": role}


async def get_current_admin(
    current_user: dict = Depends(get_current_user)
) -> dict:
    """Ensure current user is an admin."""
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


def get_analytics_service(db: AsyncSession = Depends(get_db)) -> AnalyticsService:
    """Inject AnalyticsService with db session. Routers never interact with db directly."""
    return AnalyticsService(db)
