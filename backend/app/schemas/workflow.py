from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.enums import ApplicationStatus, DevelopmentRole, InvitationStatus, TeamStatus
from app.schemas.catalogs import Identifier
from app.schemas.programs import ProgramOut
from app.schemas.profiles import ProfilePublic
from app.schemas.topics import PrerequisiteOut
from app.schemas.catalogs import InterestOut

TeamName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]*$")]
WorkflowText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000, pattern=r"^[^\x00]*$")]


class TeamWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: TeamName
    max_team_size: int = Field(default=3, ge=1, le=3, strict=True)


class InvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: Identifier
    role_in_team: DevelopmentRole | None = None


class InvitationOut(BaseModel):
    id: int
    team_id: int
    team_name: str
    user_id: int
    full_name: str
    role_in_team: DevelopmentRole
    invitation_status: InvitationStatus


class InvitationPage(BaseModel):
    items: list[InvitationOut]
    total: int
    offset: int
    limit: int


class TeamOut(BaseModel):
    program: ProgramOut | None = None
    id: int
    name: str
    leader_user_id: int
    max_team_size: int
    status: TeamStatus
    created_at: datetime
    members: list[InvitationOut]


class ApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic_id: Identifier
    justification: WorkflowText


class ApprovalWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback: WorkflowText | None = None


class RejectionWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback: WorkflowText


class ApplicationOut(BaseModel):
    id: int
    team_id: int
    team_name: str
    topic_id: int
    topic_title: str
    supervisor_id: int
    justification: str
    status: ApplicationStatus
    feedback: str | None
    submitted_at: datetime
    decided_at: datetime | None


class ApplicationPage(BaseModel):
    items: list[ApplicationOut]
    total: int
    offset: int
    limit: int


class ApplicantMember(BaseModel):
    profile: ProfilePublic
    role_in_team: DevelopmentRole
    is_leader: bool


class ApplicationTeamOut(BaseModel):
    application_id: int
    team_id: int
    team_name: str
    status: TeamStatus
    max_team_size: int
    leader_user_id: int
    roster_source: Literal["current"] = "current"
    members: list[ApplicantMember]


class SnapshotTeam(BaseModel):
    id: int
    name: str
    max_team_size: int
    leader_user_id: int
    members: list[ApplicantMember]


class SnapshotTopic(BaseModel):
    id: int
    supervisor_id: int
    title: str
    description: str
    expected_deliverables: str
    max_team_size: int
    prerequisites: list[PrerequisiteOut]
    required_roles: list[DevelopmentRole]
    interests: list[InterestOut]


class SubmissionSnapshot(BaseModel):
    version: Literal["v1"] = "v1"
    captured_at: datetime
    team: SnapshotTeam
    topic: SnapshotTopic


class ApplicationSnapshotOut(BaseModel):
    application_id: int
    snapshot: SubmissionSnapshot | None
