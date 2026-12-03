from typing import Annotated

from fastapi import APIRouter, Path, Query
from pydantic import Field

from app.api.dependencies import CurrentUser, Session, Supervisor
from app.models.enums import DevelopmentRole, TopicStatus
from app.schemas.topics import TopicOut, TopicPage, TopicWrite
from app.services import topics

router = APIRouter(prefix="/topics", tags=["Diploma topics"])
TopicId = Annotated[int, Path(gt=0, le=2147483647)]
FilterId = Annotated[int, Field(gt=0, le=2147483647)]


@router.get("", response_model=TopicPage)
async def list_topics(
    session: Session,
    user: CurrentUser,
    q: Annotated[str | None, Query(max_length=300)] = None,
    supervisor_id: Annotated[int | None, Query(gt=0, le=2147483647)] = None,
    status: TopicStatus = TopicStatus.AVAILABLE,
    skill_ids: Annotated[list[FilterId] | None, Query(max_length=256)] = None,
    required_roles: Annotated[list[DevelopmentRole] | None, Query(max_length=5)] = None,
    interest_ids: Annotated[list[FilterId] | None, Query(max_length=128)] = None,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return await topics.list_topics(session, q, supervisor_id, status, skill_ids, required_roles, interest_ids, offset, limit)


@router.get("/{topic_id}", response_model=TopicOut)
async def get_topic(topic_id: TopicId, session: Session, user: CurrentUser):
    return await topics.get_topic(session, topic_id)


@router.post("", response_model=TopicOut, status_code=201)
async def create_topic(data: TopicWrite, session: Session, user: Supervisor):
    return await topics.save_topic(session, user.id, data)


@router.put("/{topic_id}", response_model=TopicOut)
async def update_topic(topic_id: TopicId, data: TopicWrite, session: Session, user: Supervisor):
    return await topics.save_topic(session, user.id, data, topic_id)


@router.post("/{topic_id}/archive", response_model=TopicOut)
async def archive_topic(topic_id: TopicId, session: Session, user: Supervisor):
    return await topics.archive_topic(session, topic_id, user.id)
