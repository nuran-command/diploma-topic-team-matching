from typing import Annotated

from fastapi import APIRouter, Path, Request, Response

from app.api.dependencies import DepartmentAdmin, Session
from app.schemas.admin import AccountDeactivationOut, ActivationIssue, ActivationTokenOut, PasswordResetIssue, PasswordResetTokenOut, RoleChange, StaffUserCreate
from app.schemas.auth import UserOut
from app.services.roles import change_user_role, create_staff_user, deactivate_account
from app.services.activation import issue_activation
from app.services.auth_rate_limits import enforce_auth_limit
from app.services.password_reset import issue_password_reset

router = APIRouter(prefix="/admin/users", tags=["User administration"])
UserId = Annotated[int, Path(gt=0, le=2147483647)]


@router.post("", response_model=UserOut, status_code=201)
async def create_user(data: StaffUserCreate, session: Session, admin: DepartmentAdmin):
    return await create_staff_user(session, admin.id, data)


@router.patch("/{user_id}/role", response_model=UserOut)
async def assign_role(user_id: UserId, data: RoleChange, session: Session, admin: DepartmentAdmin):
    return await change_user_role(session, admin.id, user_id, data.role)


@router.post("/{user_id}/deactivate", response_model=AccountDeactivationOut)
async def deactivate_user(user_id: UserId, session: Session, admin: DepartmentAdmin):
    return await deactivate_account(session, admin.id, user_id)


@router.post("/{user_id}/activation", response_model=ActivationTokenOut)
async def create_activation(user_id: UserId, data: ActivationIssue, session: Session, admin: DepartmentAdmin, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return await issue_activation(session, admin.id, user_id)


@router.post("/{user_id}/password-reset", response_model=PasswordResetTokenOut)
async def create_password_reset(user_id: UserId, data: PasswordResetIssue, request: Request, session: Session, admin: DepartmentAdmin, response: Response):
    await enforce_auth_limit(session, request, "issue_reset", actor_id=admin.id)
    response.headers["Cache-Control"] = "no-store"
    return await issue_password_reset(session, admin.id, user_id)
