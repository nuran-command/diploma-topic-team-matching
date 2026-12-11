from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.schemas.catalogs import Identifier, InterestOut
from app.schemas.quotas import SupervisorCapacity


class SupervisorProfileWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^\x00]*$")] | None = None
    bio: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000, pattern=r"^[^\x00]*$")] | None = None
    interest_ids: list[Identifier] = Field(default_factory=list, max_length=128)

    @field_validator("department", "bio")
    @classmethod
    def empty_to_none(cls, value):
        return value or None

    @model_validator(mode="after")
    def unique_interests(self):
        if len(self.interest_ids) != len(set(self.interest_ids)):
            raise ValueError("Duplicate research interests are not allowed")
        return self


class SupervisorPublic(SupervisorCapacity):
    department: str | None
    bio: str | None
    interests: list[InterestOut]
    available_topics: int


class SupervisorPage(BaseModel):
    items: list[SupervisorPublic]
    total: int
    offset: int
    limit: int
