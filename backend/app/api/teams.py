from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.dependencies import Session, Student
from app.models.enums import InvitationStatus
from app.schemas.workflow import ApplicationCreate, ApplicationOut, InvitationCreate, InvitationOut, InvitationPage, TeamOut, TeamWrite
from app.services import applications, teams

router = APIRouter(tags=["Teams and invitations"])
ResourceId = Annotated[int, Path(gt=0, le=2147483647)]
Offset = Annotated[int, Query(ge=0, le=2147483647)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post("/teams", response_model=TeamOut, status_code=201)
async def create_team(data: TeamWrite, session: Session, user: Student):
    return await teams.create_team(session, user.id, data)


@router.get("/teams/me", response_model=TeamOut)
async def own_team(session: Session, user: Student):
    return await teams.get_team(session, user.id)


@router.get("/teams/{team_id}", response_model=TeamOut)
async def get_team(team_id: ResourceId, session: Session, user: Student):
    return await teams.get_team(session, user.id, team_id)


@router.put("/teams/{team_id}", response_model=TeamOut)
async def update_team(team_id: ResourceId, data: TeamWrite, session: Session, user: Student):
    return await teams.update_team(session, user.id, team_id, data)


@router.post("/teams/{team_id}/invitations", response_model=InvitationOut, status_code=201)
async def send_invitation(team_id: ResourceId, data: InvitationCreate, session: Session, user: Student):
    return await teams.send_invitation(session, user.id, team_id, data)


@router.post("/teams/{team_id}/leave", response_model=InvitationOut)
async def leave_team(team_id: ResourceId, session: Session, user: Student):
    return await teams.leave_team(session, user.id, team_id)


@router.get("/invitations", response_model=InvitationPage)
async def list_invitations(session: Session, user: Student, status: InvitationStatus | None = None, offset: Offset = 0, limit: Limit = 20):
    return await teams.list_invitations(session, user.id, status, offset, limit)


@router.post("/invitations/{invitation_id}/accept", response_model=InvitationOut)
async def accept_invitation(invitation_id: ResourceId, session: Session, user: Student):
    return await teams.decide_invitation(session, user.id, invitation_id, True)


@router.post("/invitations/{invitation_id}/decline", response_model=InvitationOut)
async def decline_invitation(invitation_id: ResourceId, session: Session, user: Student):
    return await teams.decide_invitation(session, user.id, invitation_id, False)


@router.post("/teams/{team_id}/applications", response_model=ApplicationOut, status_code=201)
async def submit_application(team_id: ResourceId, data: ApplicationCreate, session: Session, user: Student):
    return await applications.submit_application(session, user.id, team_id, data)
