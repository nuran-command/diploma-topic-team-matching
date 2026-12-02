from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.models.enums import UserRole
from app.schemas.auth import RegisterRequest


class StaffUserCreate(RegisterRequest):
    role: Literal[UserRole.SUPERVISOR, UserRole.DEPARTMENT_ADMIN]


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole
