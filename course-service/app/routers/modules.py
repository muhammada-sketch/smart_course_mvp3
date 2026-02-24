"""
Module Management API endpoints
REFACTORED: Thin wrapper — no business logic here.

Architecture:
    Router (HTTP handling) → ModuleService (business logic)
        → course_repository + module_repository
"""
from fastapi import APIRouter, Depends, status
from typing import List

from app.dependencies import get_current_user, get_current_instructor, get_module_service
from app.services.module_service import ModuleService
from app.schemas.module import ModuleCreate, ModuleUpdate, ModuleOut

router = APIRouter(prefix="/courses/{course_id}/modules", tags=["modules"])

# ── RBAC enforcement via Depends() ────────────────────────────────
# get_current_user       → any authenticated user
# get_current_instructor → instructor or admin only

# RBAC: instructor or admin only
@router.post("/", response_model=ModuleOut, status_code=status.HTTP_201_CREATED)
async def create_module(
    course_id: int,
    module_data: ModuleCreate,
    current_user: dict = Depends(get_current_instructor),
    service: ModuleService = Depends(get_module_service)
):
    """Create a module within a course"""
    return await service.create_module(course_id, module_data, current_user["user_id"])


# RBAC: any authenticated user
@router.get("/", response_model=List[ModuleOut])
async def list_modules(
    course_id: int,
    current_user: dict = Depends(get_current_user),
    service: ModuleService = Depends(get_module_service)
):
    """List all modules in a course"""
    return await service.list_modules(course_id)


# RBAC: any authenticated user
@router.get("/{module_id}", response_model=ModuleOut)
async def get_module(
    course_id: int,
    module_id: int,
    current_user: dict = Depends(get_current_user),
    service: ModuleService = Depends(get_module_service)
):
    """Get a specific module"""
    return await service.get_module(course_id, module_id)


# RBAC: instructor or admin only
@router.put("/{module_id}", response_model=ModuleOut)
async def update_module(
    course_id: int,
    module_id: int,
    module_data: ModuleUpdate,
    current_user: dict = Depends(get_current_instructor),
    service: ModuleService = Depends(get_module_service)
):
    """Update a module"""
    return await service.update_module(course_id, module_id, module_data, current_user["user_id"])


# RBAC: instructor or admin only
@router.delete("/{module_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_module(
    course_id: int,
    module_id: int,
    current_user: dict = Depends(get_current_instructor),
    service: ModuleService = Depends(get_module_service)
):
    """Delete a module"""
    await service.delete_module(course_id, module_id, current_user["user_id"])
