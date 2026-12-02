from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.dependencies import CurrentUser, Session, Student
from app.models.enums import DevelopmentRole
from app.schemas.profiles import ProfileOut, ProfilePage, ProfilePublic, ProfileWrite
from app.services import profiles

router = APIRouter(prefix="/profiles", tags=["Student profiles"])
UserId = Annotated[int, Path(gt=0, le=2147483647)]


@router.get("/me", response_model=ProfileOut)
async def get_own_profile(session: Session, user: Student):
    return await profiles.get_own_profile(session, user.id)


@router.put("/me", response_model=ProfileOut)
async def update_own_profile(data: ProfileWrite, session: Session, user: Student):
    return await profiles.save_profile(session, user.id, data)


@router.get("", response_model=ProfilePage)
async def list_profiles(
    session: Session,
    user: CurrentUser,
    primary_role: DevelopmentRole | None = None,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return await profiles.list_profiles(session, primary_role, offset, limit)


@router.get("/{user_id}", response_model=ProfilePublic)
async def get_student_profile(user_id: UserId, session: Session, user: CurrentUser):
    return await profiles.get_profile(session, user_id)
