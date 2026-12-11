from typing import Annotated

from fastapi import APIRouter, Path, Query
from pydantic import Field

from app.api.dependencies import CurrentUser, Session, Supervisor
from app.schemas.supervisors import SupervisorPage, SupervisorProfileWrite, SupervisorPublic
from app.services import supervisors

router = APIRouter(prefix="/supervisors", tags=["Supervisor profiles"])
SupervisorId = Annotated[int, Path(gt=0, le=2147483647)]
FilterId = Annotated[int, Field(gt=0, le=2147483647)]


@router.get("/me", response_model=SupervisorPublic)
async def own_profile(session: Session, user: Supervisor):
    return await supervisors.get_supervisor(session, user.id)


@router.put("/me", response_model=SupervisorPublic)
async def update_own_profile(data: SupervisorProfileWrite, session: Session, user: Supervisor):
    return await supervisors.save_supervisor(session, user.id, data)


@router.get("", response_model=SupervisorPage)
async def list_supervisors(
    session: Session,
    user: CurrentUser,
    q: Annotated[str | None, Query(max_length=200)] = None,
    interest_ids: Annotated[list[FilterId] | None, Query(max_length=128)] = None,
    has_capacity: bool | None = None,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return await supervisors.list_supervisors(session, q, interest_ids, has_capacity, offset, limit)


@router.get("/{supervisor_id}", response_model=SupervisorPublic)
async def get_supervisor(supervisor_id: SupervisorId, session: Session, user: CurrentUser):
    return await supervisors.get_supervisor(session, supervisor_id)
