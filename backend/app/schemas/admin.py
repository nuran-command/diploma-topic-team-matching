from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AdminAuditAction, UserRole
from app.schemas.auth import RegisterRequest


class StaffUserCreate(RegisterRequest):
    role: Literal[UserRole.SUPERVISOR, UserRole.DEPARTMENT_ADMIN]


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole


class IdentityConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity_confirmed: bool = Field(strict=True)

    @field_validator("identity_confirmed")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Verify the account owner's identity before issuing a token")
        return value


class ActivationIssue(IdentityConfirmation):
    pass


class PasswordResetIssue(IdentityConfirmation):
    pass


class ActivationTokenOut(BaseModel):
    user_id: int
    activation_token: str = Field(repr=False)
    expires_at: datetime


class PasswordResetTokenOut(BaseModel):
    user_id: int
    reset_token: str = Field(repr=False)
    expires_at: datetime


class AccountDeactivationOut(BaseModel):
    user_id: int
    deactivated_at: datetime



class AdminAuditItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_id: int
    action: AdminAuditAction
    target_user_id: int | None
    details: dict[str, int | str]
    created_at: datetime


class AdminAuditPage(BaseModel):
    items: list[AdminAuditItem]
    next_before_id: int | None
