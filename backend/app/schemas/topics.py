from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.enums import DevelopmentRole, TopicStatus
from app.schemas.catalogs import Identifier, InterestOut
from app.schemas.quotas import SupervisorCapacity

TopicText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000, pattern=r"^[^\x00]+$")]


class PrerequisiteWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: Identifier
    min_proficiency: int = Field(ge=1, le=5, strict=True)


class TopicWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300, pattern=r"^[^\x00]+$")]
    description: TopicText
    expected_deliverables: TopicText
    max_team_size: int = Field(default=3, ge=2, le=2147483647, strict=True)
    prerequisites: list[PrerequisiteWrite] = Field(default_factory=list, max_length=256)
    required_roles: list[DevelopmentRole] = Field(default_factory=list, max_length=5)
    interest_ids: list[Identifier] = Field(default_factory=list, max_length=128)

    @model_validator(mode="after")
    def unique_associations(self):
        skill_ids = [item.skill_id for item in self.prerequisites]
        for values in (skill_ids, self.required_roles, self.interest_ids):
            if len(values) != len(set(values)):
                raise ValueError("Duplicate skills, roles, or interests are not allowed")
        return self


class PrerequisiteOut(PrerequisiteWrite):
    name: str
    category: str


class TopicOut(BaseModel):
    id: int
    supervisor_id: int
    supervisor: SupervisorCapacity
    title: str
    description: str
    expected_deliverables: str
    max_team_size: int
    status: TopicStatus
    prerequisites: list[PrerequisiteOut]
    required_roles: list[DevelopmentRole]
    interests: list[InterestOut]


class TopicPage(BaseModel):
    items: list[TopicOut]
    total: int
    offset: int
    limit: int
