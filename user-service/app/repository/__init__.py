"""
Repository Layer - Data Access

Exports all repository functions for easy importing
"""
from app.repository.user_repository import (
    get_user_by_email,
    get_user_by_id,
    create_user,
    authenticate_user,
    update_user_role
)

__all__ = [
    "get_user_by_email",
    "get_user_by_id",
    "create_user",
    "authenticate_user",
    "update_user_role"
]
