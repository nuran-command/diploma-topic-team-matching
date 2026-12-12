from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints, field_validator

from app.core.config import settings
from app.models.enums import DevelopmentRole, UserRole
from app.schemas.catalogs import CatalogName
from app.schemas.auth import UserOut

ImportRole = Literal[UserRole.STUDENT, UserRole.SUPERVISOR]
ImportName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]+$")]


class ImportIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: ImportName

    @field_validator("email")
    @classmethod
    def university_email(cls, value: str) -> str:
        value = value.lower()
        if value.rsplit("@", 1)[1] not in settings.UNIVERSITY_EMAIL_DOMAINS:
            raise ValueError("Use an allowed university email domain")
        return value


class StudentImport(ImportIdentity):
    student_id: CatalogName
    program_code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")]
    primary_role: DevelopmentRole


class SupervisorImport(ImportIdentity):
    department: ImportName | None = None


class ImportIssue(BaseModel):
    field: str
    code: str
    message: str


class ImportRow(BaseModel):
    row_number: int
    data: StudentImport | SupervisorImport | None
    errors: list[ImportIssue]
    valid: bool


class ImportPreview(BaseModel):
    role: ImportRole
    total_rows: int
    valid_rows: int
    invalid_rows: int
    can_import: bool
    persisted: Literal[False] = False
    confirmation_token: str | None = None
    rows: list[ImportRow]


class ImportResult(BaseModel):
    role: ImportRole
    imported_rows: int
    persisted: Literal[True] = True
    activation_required: Literal[True] = True
    users: list[UserOut]
