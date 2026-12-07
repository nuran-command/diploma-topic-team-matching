from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.catalogs import Identifier


class ProgramWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]*$")]


class ProgramOut(ProgramWrite):
    model_config = ConfigDict(from_attributes=True)

    id: int


class ProgramAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program_id: Identifier
