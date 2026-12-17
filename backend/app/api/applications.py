from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.dependencies import Session, Student, Supervisor, require_roles
from app.models import User
from app.models.enums import ApplicationStatus, UserRole
from app.schemas.workflow import ApplicationOut, ApplicationPage, ApplicationTeamOut, ApprovalWrite, RejectionWrite
from app.services import applications
from app.schemas.workflow import ApplicationSnapshotOut

router = APIRouter(prefix="/applications", tags=["Topic applications"])
ApplicantOrSupervisor = Annotated[User, Depends(require_roles(UserRole.STUDENT, UserRole.SUPERVISOR))]
ApplicationId = Annotated[int, Path(gt=0, le=2147483647)]


@router.get("", response_model=ApplicationPage)
async def list_applications(
    session: Session,
    user: ApplicantOrSupervisor,
    status: ApplicationStatus | None = None,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return await applications.list_applications(session, user, status, offset, limit)


@router.get("/{application_id}", response_model=ApplicationOut)
async def get_application(application_id: ApplicationId, session: Session, user: ApplicantOrSupervisor):
    return await applications.get_application(session, user, application_id)


@router.post("/{application_id}/approve", response_model=ApplicationOut)
async def approve_application(application_id: ApplicationId, data: ApprovalWrite, session: Session, user: Supervisor):
    return await applications.decide_application(session, user.id, application_id, True, data.feedback)


@router.get("/{application_id}/team", response_model=ApplicationTeamOut)
async def get_application_team(application_id: ApplicationId, session: Session, user: Supervisor):
    return await applications.get_application_team(session, user, application_id)


@router.get("/{application_id}/snapshot", response_model=ApplicationSnapshotOut)
async def get_application_snapshot(application_id: ApplicationId, session: Session, user: ApplicantOrSupervisor):
    return await applications.get_application_snapshot(session, user, application_id)


@router.post("/{application_id}/reject", response_model=ApplicationOut)
async def reject_application(application_id: ApplicationId, data: RejectionWrite, session: Session, user: Supervisor):
    return await applications.decide_application(session, user.id, application_id, False, data.feedback)


@router.post("/{application_id}/withdraw", response_model=ApplicationOut)
async def withdraw_application(application_id: ApplicationId, session: Session, user: Student):
    return await applications.withdraw_application(session, user.id, application_id)
