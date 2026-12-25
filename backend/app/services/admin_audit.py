from sqlalchemy import select

from app.models import AdminAuditEvent
from app.schemas.admin import AdminAuditItem, AdminAuditPage


def record_admin_action(
    session, actor_id, action, *, target_user_id=None, details=None
):
    session.add(
        AdminAuditEvent(
            actor_id=actor_id,
            action=action,
            target_user_id=target_user_id,
            details={} if details is None else details,
        )
    )


async def list_admin_actions(session, action, actor_id, before_id, limit):
    query = select(AdminAuditEvent)
    if action is not None:
        query = query.where(AdminAuditEvent.action == action)
    if actor_id is not None:
        query = query.where(AdminAuditEvent.actor_id == actor_id)
    if before_id is not None:
        query = query.where(AdminAuditEvent.id < before_id)
    events = (
        await session.scalars(
            query.order_by(AdminAuditEvent.id.desc()).limit(limit + 1)
        )
    ).all()
    items = [AdminAuditItem.model_validate(event) for event in events[:limit]]
    next_before_id = items[-1].id if len(events) > limit else None
    return AdminAuditPage(items=items, next_before_id=next_before_id)
