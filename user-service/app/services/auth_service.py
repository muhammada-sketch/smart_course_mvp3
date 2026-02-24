"""
Authentication Service
Business logic for user authentication and registration

Responsibilities:
- User registration with validation
- User authentication (login)
- Token generation
- Business rules enforcement
"""
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException, status
from typing import Dict

from app.repository import user_repository
from app.schemas.user import UserCreate, UserOut, LoginRequest, Token
from app.models.user import User, UserRole
from app.core.security import create_access_token
from app.core.kafka import emit_user_registered


class AuthService:
    """
    Authentication service following service layer pattern
    Handles all authentication-related business logic

    UPDATED: Now holds database session internally (no db passing from router)
    """

    def __init__(self, db: AsyncSession):
        """
        Initialize auth service with database session

        Args:
            db: Database session (injected via dependency)
        """
        self.db = db

    async def register_user(
        self,
        user_data: UserCreate
    ) -> User:
        """
        Register a new user with business logic validation

        Business Rules:
        - Email must be unique
        - Password must meet requirements (validated by Pydantic)
        - Default role is STUDENT
        - Email is case-insensitive

        Args:
            db: Database session
            user_data: User registration data

        Returns:
            Created user object

        Raises:
            HTTPException 400: If email already exists
        """
        # Business Rule: Check for duplicate email (case-insensitive)
        email_lower = user_data.email.lower()
        existing_user = await user_repository.get_user_by_email(self.db, email_lower)

        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )

        # Business Rule: Ensure role is valid (student by default)
        role = user_data.role if user_data.role else UserRole.STUDENT

        # Call repository to create user (pure data access)
        user = await user_repository.create_user(
            db=self.db,
            email=email_lower,
            password=user_data.password,
            name=user_data.name,
            role=role
        )

        # Emit event for analytics (non-blocking — failure does not roll back registration)
        await emit_user_registered(
            user_id=user.id,
            email=user.email,
            role=user.role.value
        )

        return user

    async def login_user(
        self,
        login_data: LoginRequest
    ) -> Token:
        """
        Authenticate user and generate JWT token

        Business Rules:
        - Email is case-insensitive
        - Invalid credentials return generic error (security best practice)
        - Token includes user metadata (id, email, role)

        Args:
            db: Database session
            login_data: Login credentials

        Returns:
            JWT access token with metadata

        Raises:
            HTTPException 401: If credentials are invalid
        """
        # Business Rule: Authenticate with case-insensitive email
        email_lower = login_data.email.lower()
        user = await user_repository.authenticate_user(
            self.db,
            email_lower,
            login_data.password
        )

        if not user:
            # Security best practice: Generic error message
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Business Logic: Generate JWT token with user metadata
        token_data = self._prepare_token_data(user)
        access_token = create_access_token(data=token_data)

        return Token(access_token=access_token, token_type="bearer")

    def _prepare_token_data(self, user: User) -> Dict:
        """
        Prepare JWT token payload with user metadata

        Business Logic: What data to include in JWT
        - user_id: For identifying user
        - email: For user reference
        - role: For authorization checks

        Args:
            user: User object

        Returns:
            Dictionary with token data
        """
        return {
            "user_id": user.id,
            "email": user.email,
            "role": user.role.value  # Convert enum to string
        }
