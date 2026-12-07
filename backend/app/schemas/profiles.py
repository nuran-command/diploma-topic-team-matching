from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from app.models.enums import DevelopmentRole
from app.schemas.catalogs import CatalogName, Identifier, InterestOut
from app.schemas.programs import ProgramOut


class ProfileSkillWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: Identifier
    proficiency: int = Field(ge=1, le=5, strict=True)


class ProfileWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: CatalogName
    primary_role: DevelopmentRole
    gpa: FiniteFloat | None = Field(default=None, ge=0)
    bio: str | None = Field(default=None, max_length=5000, pattern=r"^[^\x00]*$")
    preferred_methodologies: str | None = Field(default=None, max_length=2000, pattern=r"^[^\x00]*$")
    skills: list[ProfileSkillWrite] = Field(default_factory=list, max_length=256)
    interest_ids: list[Identifier] = Field(default_factory=list, max_length=128)

    @model_validator(mode="after")
    def unique_associations(self):
        skill_ids = [item.skill_id for item in self.skills]
        if len(skill_ids) != len(set(skill_ids)) or len(self.interest_ids) != len(set(self.interest_ids)):
            raise ValueError("Duplicate skills or interests are not allowed")
        return self


class ProfileSkillOut(ProfileSkillWrite):
    name: str
    category: str


class ProfilePublic(BaseModel):
    program: ProgramOut | None = None
    user_id: int
    full_name: str
    primary_role: DevelopmentRole
    bio: str | None
    preferred_methodologies: str | None
    skills: list[ProfileSkillOut]
    interests: list[InterestOut]


class ProfileOut(ProfilePublic):
    student_id: str
    gpa: float | None


class ProfilePage(BaseModel):
    items: list[ProfilePublic]
    total: int
    offset: int
    limit: int
