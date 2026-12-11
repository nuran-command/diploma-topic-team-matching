from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select

from app.models import Interest, SupervisorInterest, SupervisorProfile, Topic, User
from app.models.enums import TopicStatus, UserRole
from app.schemas.catalogs import InterestOut
from app.schemas.supervisors import SupervisorPage, SupervisorPublic
from app.services.catalogs import validate_catalog_ids
from app.services.quotas import supervisor_quota_query
from app.services.workflow import workflow_transaction


def supervisor_query():
    capacity = supervisor_quota_query().subquery()
    available = select(Topic.supervisor_id, func.count().label("count")).where(Topic.status == TopicStatus.AVAILABLE).group_by(Topic.supervisor_id).subquery()
    return (
        select(capacity.c.supervisor_id, capacity.c.full_name, capacity.c.max_teams, capacity.c.approved_teams, capacity.c.remaining_teams, SupervisorProfile.department, SupervisorProfile.bio, func.coalesce(available.c.count, 0).label("available_topics"))
        .join(SupervisorProfile, SupervisorProfile.user_id == capacity.c.supervisor_id)
        .outerjoin(available, available.c.supervisor_id == capacity.c.supervisor_id)
    )


async def supervisor_views(session, rows):
    ids = [row["supervisor_id"] for row in rows]
    interests = defaultdict(list)
    if ids:
        query = select(SupervisorInterest.supervisor_id, Interest.id, Interest.name).join(Interest, Interest.id == SupervisorInterest.interest_id).where(SupervisorInterest.supervisor_id.in_(ids)).order_by(SupervisorInterest.supervisor_id, Interest.id)
        for supervisor_id, interest_id, name in await session.execute(query):
            interests[supervisor_id].append(InterestOut(id=interest_id, name=name))
    return [SupervisorPublic(**row, interests=interests[row["supervisor_id"]]) for row in rows]


async def get_supervisor(session, supervisor_id):
    rows = (await session.execute(supervisor_query().where(SupervisorProfile.user_id == supervisor_id))).mappings().all()
    if not rows:
        raise HTTPException(status_code=404, detail="Supervisor not found")
    return (await supervisor_views(session, rows))[0]


async def list_supervisors(session, q, interest_ids, has_capacity, offset, limit):
    query = supervisor_query()
    if q and q.strip():
        term = q.strip().lower()
        query = query.where(or_(func.lower(SupervisorProfile.department).contains(term, autoescape=True), func.lower(query.selected_columns.full_name).contains(term, autoescape=True)))
    for interest_id in sorted(set(interest_ids or [])):
        query = query.where(select(SupervisorInterest.supervisor_id).where(SupervisorInterest.supervisor_id == SupervisorProfile.user_id, SupervisorInterest.interest_id == interest_id).exists())
    if has_capacity is not None:
        query = query.where(query.selected_columns.remaining_teams > 0 if has_capacity else query.selected_columns.remaining_teams == 0)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(SupervisorProfile.user_id).offset(offset).limit(limit))).mappings().all()
    return SupervisorPage(items=await supervisor_views(session, rows), total=total, offset=offset, limit=limit)


@workflow_transaction
async def save_supervisor(session, user_id, data):
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update(read=True).execution_options(populate_existing=True))
    if user is None or user.role != UserRole.SUPERVISOR:
        raise HTTPException(status_code=403, detail="Only supervisors can edit their own public profile")
    profile = await session.scalar(select(SupervisorProfile).where(SupervisorProfile.user_id == user_id).with_for_update().execution_options(populate_existing=True))
    if profile is None:
        raise HTTPException(status_code=404, detail="Supervisor not found")
    await validate_catalog_ids(session, [], data.interest_ids)
    profile.department, profile.bio = data.department, data.bio
    await session.execute(delete(SupervisorInterest).where(SupervisorInterest.supervisor_id == user_id))
    session.add_all(SupervisorInterest(supervisor_id=user_id, interest_id=interest_id) for interest_id in data.interest_ids)
    await session.flush()
    return await get_supervisor(session, user_id)
