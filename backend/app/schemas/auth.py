from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from app.core.config import settings
from app.models.enums import UserRole


class PasswordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=8, max_length=72, repr=False, json_schema_extra={"writeOnly": True})

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must contain at most 72 UTF-8 bytes")
        return value


class Credentials(PasswordInput):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class TokenPasswordInput(PasswordInput):
    token: Annotated[str, StringConstraints(min_length=43, max_length=43, pattern=r"^[A-Za-z0-9_-]{43}$")] = Field(repr=False, json_schema_extra={"writeOnly": True})


class ActivationRequest(TokenPasswordInput):
    pass


class PasswordResetRequest(TokenPasswordInput):
    pass


class RegisterRequest(Credentials):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]+$")]

    @field_validator("email")
    @classmethod
    def validate_university_email(cls, value: str) -> str:
        if value.rsplit("@", 1)[1] not in settings.UNIVERSITY_EMAIL_DOMAINS:
            raise ValueError("Use an allowed university email domain")
        return value


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: UserRole
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
