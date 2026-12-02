from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Identifier = Annotated[int, Field(gt=0, le=2147483647, strict=True)]
CatalogName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00]+$")]


class InterestWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: CatalogName


class SkillWrite(InterestWrite):
    category: CatalogName


class InterestOut(InterestWrite):
    model_config = ConfigDict(from_attributes=True)

    id: int


class SkillOut(SkillWrite):
    model_config = ConfigDict(from_attributes=True)

    id: int
