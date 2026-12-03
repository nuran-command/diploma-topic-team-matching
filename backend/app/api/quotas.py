from typing import Annotated

from fastapi import APIRouter, Path

from app.api.dependencies import DepartmentAdmin, Session
from app.schemas.quotas import AllocationStatistics, QuotaWrite, SupervisorOverview
from app.services import quotas

router = APIRouter(prefix="/admin", tags=["Supervisor quotas and allocation statistics"])
SupervisorId = Annotated[int, Path(gt=0, le=2147483647)]


@router.get("/supervisors", response_model=list[SupervisorOverview])
async def list_supervisors(session: Session, admin: DepartmentAdmin):
    return await quotas.list_supervisors(session)


@router.get("/supervisors/{supervisor_id}/quota", response_model=SupervisorOverview)
async def get_quota(supervisor_id: SupervisorId, session: Session, admin: DepartmentAdmin):
    return await quotas.get_quota(session, supervisor_id)


@router.put("/supervisors/{supervisor_id}/quota", response_model=SupervisorOverview)
async def update_quota(supervisor_id: SupervisorId, data: QuotaWrite, session: Session, admin: DepartmentAdmin):
    return await quotas.set_quota(session, admin.id, supervisor_id, data.max_teams)


@router.get("/allocations/statistics", response_model=AllocationStatistics)
async def allocation_statistics(session: Session, admin: DepartmentAdmin):
    return await quotas.allocation_statistics(session)
