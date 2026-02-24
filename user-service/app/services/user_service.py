"""
User Service
Business logic for user management operations

Responsibilities:
- User profile management
- Role management with authorization
- Business rules enforcement
"""
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException, status
from typing import Optional

from app.repository import user_repository
from app.models.user import User, UserRole
from app.core.security import verify_password, hash_password


class UserService:
    """
    UPDATED: Now holds database session internally (no db passing from router)
    """

    def __init__(self, db: AsyncSession):
        """
        Initialize user service with database session
        Args:
            db: Database session (injected via dependency)
        """
        self.db = db

    async def get_user_by_id(
        self,
        user_id: int
    ) -> User:
        user = await user_repository.get_user_by_id(self.db, user_id)

        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with id {user_id} not found"
            )

        return user

    async def update_user_role(
        self,
        user_id: int,
        new_role: UserRole,
        requester: User
    ) -> User:
        """
        Update user role with business rules and authorization

        Business Rules:
        1. Only admins can change roles (enforced by dependency)
        2. User cannot change their own role (prevent privilege escalation)
        3. Target user must exist
        4. Role change is logged (future enhancement)

        Args:
            db: Database session
            user_id: ID of user to update
            new_role: New role to assign
            requester: User making the request (must be admin)

        Returns:
            Updated user object

        Raises:
            HTTPException 400: If trying to change own role
            HTTPException 404: If user not found
        """
        # Business Rule: Cannot change own role (prevent privilege escalation)
        if requester.id == user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot modify your own role"
            )

        # Business Rule: User must exist
        user = await user_repository.get_user_by_id(self.db, user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with id {user_id} not found"
            )

        # Business Logic: Track what changed (for audit logging)
        old_role = user.role

        # Call repository to update
        updated_user = await user_repository.update_user_role(self.db, user_id, new_role)

        return updated_user

    async def get_user_profile(
        self,
        current_user: User
    ) -> User:
        """
        Get current user's profile

        Business Rules:
        - User is already authenticated (from dependency)
        - Just return the user object

        Args:
            current_user: Current authenticated user
        Returns:
            User object
        """
        return current_user

    async def update_user_profile(
        self,
        current_user: User,
        name: Optional[str]
    ) -> User:
        """
        Update current user's profile name.

        Business Rules:
        - Only name can be updated (email is immutable)
        - User can only update their own profile (enforced by router via dependency)
        - No-op if name is not provided or unchanged

        Args:
            current_user: Already-authenticated user from dependency
            name: New display name

        Returns:
            Updated user object
        """
        if name is None or name == current_user.name:
            return current_user

        return await user_repository.update_user_name(self.db, current_user, name)

    async def change_password(
        self,
        current_user: User,
        current_password: str,
        new_password: str
    ) -> None:
        """
        Change current user's password.

        Business Rules:
        - Current password must be correct
        - New password must differ from current password

        Args:
            current_user: Already-authenticated user from dependency
            current_password: User's existing password (plain text)
            new_password: Desired new password (plain text)

        Raises:
            HTTPException 400: If current password is wrong
            HTTPException 400: If new password is the same as current
        """
        if not verify_password(current_password, current_user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect"
            )

        if current_password == new_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password must differ from current password"
            )

        new_hashed = hash_password(new_password)
        await user_repository.update_user_password(self.db, current_user, new_hashed)