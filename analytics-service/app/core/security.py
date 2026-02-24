"""
Security module for Analytics Service
JWT token verification only (tokens are issued by User Service)
"""
from typing import Optional
from jose import JWTError, jwt
from app.core.config import get_settings

settings = get_settings()


def verify_token(token: str) -> Optional[dict]:
    """
    Verify and decode a JWT token issued by User Service.
    Returns decoded payload if valid, None otherwise.
    """
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm]
        )
        return payload
    except JWTError:
        return None
