from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import Session, Student
from app.schemas.recommendations import TeammateRecommendations, TopicRecommendations
from app.services import recommendations

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])
Offset = Annotated[int, Query(ge=0, le=2147483647)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("/topics", response_model=TopicRecommendations)
async def recommend_topics(session: Session, user: Student, offset: Offset = 0, limit: Limit = 20):
    return await recommendations.recommend_topics(session, user.id, offset, limit)


@router.get("/teammates", response_model=TeammateRecommendations)
async def recommend_teammates(session: Session, user: Student, offset: Offset = 0, limit: Limit = 20):
    return await recommendations.recommend_teammates(session, user.id, offset, limit)
