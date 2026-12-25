from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.dependencies import DepartmentAdmin, Session
from app.models.enums import AdminAuditAction
from app.schemas.admin import AdminAuditPage
from app.services.admin_audit import list_admin_actions

router = APIRouter(prefix="/admin", tags=["Admin audit"])


@router.get("/audit-log", response_model=AdminAuditPage)
async def get_audit_log(
    session: Session,
    admin: DepartmentAdmin,
    response: Response,
    action: AdminAuditAction | None = None,
    actor_id: Annotated[int | None, Query(gt=0, le=2147483647)] = None,
    before_id: Annotated[int | None, Query(gt=0, le=9223372036854775807)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    response.headers["Cache-Control"] = "no-store"
    return await list_admin_actions(session, action, actor_id, before_id, limit)
