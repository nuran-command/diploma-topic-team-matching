from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Interest, Skill, Topic, TopicInterest, TopicPrerequisite, TopicRole
from app.models.enums import TopicStatus
from app.schemas.catalogs import InterestOut
from app.schemas.quotas import SupervisorCapacity
from app.schemas.topics import PrerequisiteOut, TopicOut, TopicPage, TopicWrite
from app.services.catalogs import validate_catalog_ids
from app.services.quotas import lock_supervisor_account, supervisor_quota_query


def topic_query():
    capacity = supervisor_quota_query().subquery()
    return select(Topic, capacity.c.full_name, capacity.c.max_teams, capacity.c.approved_teams, capacity.c.remaining_teams).join(capacity, capacity.c.supervisor_id == Topic.supervisor_id)


async def topic_views(session: AsyncSession, rows) -> list[TopicOut]:
    if not rows:
        return []
    ids = [row[0].id for row in rows]
    prerequisites, interests, roles = defaultdict(list), defaultdict(list), defaultdict(list)
    query = select(TopicPrerequisite.topic_id, TopicPrerequisite.skill_id, TopicPrerequisite.min_proficiency, Skill.name, Skill.category).join(Skill, Skill.id == TopicPrerequisite.skill_id).where(TopicPrerequisite.topic_id.in_(ids)).order_by(TopicPrerequisite.topic_id, TopicPrerequisite.skill_id)
    for topic_id, skill_id, level, name, category in await session.execute(query):
        prerequisites[topic_id].append(PrerequisiteOut(skill_id=skill_id, min_proficiency=level, name=name, category=category))
    query = select(TopicInterest.topic_id, Interest.id, Interest.name).join(Interest, Interest.id == TopicInterest.interest_id).where(TopicInterest.topic_id.in_(ids)).order_by(TopicInterest.topic_id, Interest.id)
    for topic_id, interest_id, name in await session.execute(query):
        interests[topic_id].append(InterestOut(id=interest_id, name=name))
    for topic_id, role in await session.execute(select(TopicRole.topic_id, TopicRole.role).where(TopicRole.topic_id.in_(ids)).order_by(TopicRole.topic_id, TopicRole.role)):
        roles[topic_id].append(role)
    result = []
    for row in rows:
        topic = row[0]
        capacity = SupervisorCapacity(supervisor_id=topic.supervisor_id, full_name=row.full_name, max_teams=row.max_teams, approved_teams=row.approved_teams, remaining_teams=row.remaining_teams)
        result.append(TopicOut(
            id=topic.id, supervisor_id=topic.supervisor_id, supervisor=capacity, title=topic.title,
            description=topic.description, expected_deliverables=topic.expected_deliverables,
            max_team_size=topic.max_team_size, status=topic.status, prerequisites=prerequisites[topic.id],
            required_roles=roles[topic.id], interests=interests[topic.id],
        ))
    return result


async def get_topic(session: AsyncSession, topic_id: int) -> TopicOut:
    rows = (await session.execute(topic_query().where(Topic.id == topic_id).execution_options(populate_existing=True))).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Topic not found")
    return (await topic_views(session, rows))[0]


async def list_topics(session: AsyncSession, q, supervisor_id, status, skill_ids, required_roles, interest_ids, offset, limit) -> TopicPage:
    query = topic_query().where(Topic.status == status)
    if q and q.strip():
        query = query.where(or_(func.lower(Topic.title).contains(q.strip().lower(), autoescape=True), func.lower(Topic.description).contains(q.strip().lower(), autoescape=True)))
    if supervisor_id is not None:
        query = query.where(Topic.supervisor_id == supervisor_id)
    for skill_id in sorted(set(skill_ids or [])):
        query = query.where(Topic.prerequisites.any(TopicPrerequisite.skill_id == skill_id))
    for role in sorted(set(required_roles or [])):
        query = query.where(Topic.roles.any(TopicRole.role == role))
    for interest_id in sorted(set(interest_ids or [])):
        query = query.where(Topic.interests.any(TopicInterest.interest_id == interest_id))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(Topic.id).offset(offset).limit(limit))).all()
    return TopicPage(items=await topic_views(session, rows), total=total or 0, offset=offset, limit=limit)


async def owned_topic(session: AsyncSession, topic_id: int, supervisor_id: int) -> Topic:
    topic = await session.scalar(select(Topic).where(Topic.id == topic_id).with_for_update().execution_options(populate_existing=True))
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found")
    if topic.supervisor_id != supervisor_id:
        raise HTTPException(status_code=403, detail="Topic belongs to another supervisor")
    return topic


async def save_topic(session: AsyncSession, supervisor_id: int, data: TopicWrite, topic_id: int | None = None) -> TopicOut:
    await lock_supervisor_account(session, supervisor_id)
    if topic_id is None:
        topic = Topic(supervisor_id=supervisor_id)
    else:
        topic = await owned_topic(session, topic_id, supervisor_id)
        if topic.status != TopicStatus.AVAILABLE:
            raise HTTPException(status_code=409, detail="Only available topics can be edited")
    await validate_catalog_ids(session, [item.skill_id for item in data.prerequisites], data.interest_ids)
    for field, value in data.model_dump(exclude={"prerequisites", "required_roles", "interest_ids"}).items():
        setattr(topic, field, value)
    if topic_id is None:
        session.add(topic)
    await session.flush()
    for model in (TopicPrerequisite, TopicInterest, TopicRole):
        await session.execute(delete(model).where(model.topic_id == topic.id))
    session.add_all(TopicPrerequisite(topic_id=topic.id, **item.model_dump()) for item in data.prerequisites)
    session.add_all(TopicInterest(topic_id=topic.id, interest_id=value) for value in data.interest_ids)
    session.add_all(TopicRole(topic_id=topic.id, role=value) for value in data.required_roles)
    await session.flush()
    response = await get_topic(session, topic.id)
    await session.commit()
    return response


async def archive_topic(session: AsyncSession, topic_id: int, supervisor_id: int) -> TopicOut:
    await lock_supervisor_account(session, supervisor_id)
    topic = await owned_topic(session, topic_id, supervisor_id)
    if topic.status == TopicStatus.ALLOCATED:
        raise HTTPException(status_code=409, detail="An allocated topic cannot be archived")
    topic.status = TopicStatus.ARCHIVED
    await session.flush()
    response = await get_topic(session, topic_id)
    await session.commit()
    return response
