"""
Endpoints:
- POST /register: Create new user (default role: student)
- POST /login: Authenticate and return JWT token

Architecture:
Router (thin wrapper) → Service Layer (business logic) → Repository (data access)
"""
from fastapi import APIRouter, Depends, status

from app.schemas.user import UserCreate, UserOut, LoginRequest, Token
from app.services.auth_service import AuthService
from app.dependencies import get_auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])

# ── RBAC: PUBLIC endpoints — no token required ────────────────────

@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_data: UserCreate,
    auth_service: AuthService = Depends(get_auth_service)  #db injected internally
):
    """
    Register a new user

    Args:
        user_data: UserCreate schema with email, password, optional name
        auth_service: Injected auth service (has db internally)

    Returns:
        Created user object (without password)
    """
    #Router job: Just call service and return result
    user = await auth_service.register_user(user_data)
    return user


@router.post("/login", response_model=Token)
async def login(
    login_data: LoginRequest,
    auth_service: AuthService = Depends(get_auth_service)  # ✅ db injected internally
):
    #Router.... call service and return result
    token = await auth_service.login_user(login_data)
    return token
    """
    Authenticate user and return JWT access token
    Args:
        login_data: LoginRequest with email and password
        auth_service: Injected auth service (has db internally)
    Returns:
        JWT access token with user metadata
    Raises:
        HTTPException 401: If credentials are invalid (raised by service)
    """
