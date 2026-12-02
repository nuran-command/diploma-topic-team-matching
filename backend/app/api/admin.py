from typing import Annotated

from fastapi import APIRouter, Path

from app.api.dependencies import DepartmentAdmin, Session
from app.schemas.admin import RoleChange, StaffUserCreate
from app.schemas.auth import UserOut
from app.services.roles import change_user_role, create_staff_user

router = APIRouter(prefix="/admin/users", tags=["User administration"])
UserId = Annotated[int, Path(gt=0, le=2147483647)]


@router.post("", response_model=UserOut, status_code=201)
async def create_user(data: StaffUserCreate, session: Session, admin: DepartmentAdmin):
    return await create_staff_user(session, admin.id, data)


@router.patch("/{user_id}/role", response_model=UserOut)
async def assign_role(user_id: UserId, data: RoleChange, session: Session, admin: DepartmentAdmin):
    return await change_user_role(session, admin.id, user_id, data.role)
