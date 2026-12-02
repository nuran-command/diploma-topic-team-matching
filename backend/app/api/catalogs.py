from typing import Annotated

from fastapi import APIRouter, Path, Response
from sqlalchemy import select

from app.api.dependencies import CurrentUser, DepartmentAdmin, Session
from app.models import Interest, Skill
from app.schemas.catalogs import InterestOut, InterestWrite, SkillOut, SkillWrite
from app.services.catalogs import delete_catalog_item, save_catalog_item

router = APIRouter(tags=["Skills and interests"])
CatalogId = Annotated[int, Path(gt=0, le=2147483647)]


@router.get("/skills", response_model=list[SkillOut])
async def list_skills(session: Session, user: CurrentUser):
    return list(await session.scalars(select(Skill).order_by(Skill.id)))


@router.post("/skills", response_model=SkillOut, status_code=201)
async def create_skill(data: SkillWrite, session: Session, admin: DepartmentAdmin):
    return await save_catalog_item(session, Skill, admin.id, data.model_dump())


@router.put("/skills/{item_id}", response_model=SkillOut)
async def update_skill(item_id: CatalogId, data: SkillWrite, session: Session, admin: DepartmentAdmin):
    return await save_catalog_item(session, Skill, admin.id, data.model_dump(), item_id)


@router.delete("/skills/{item_id}", status_code=204)
async def delete_skill(item_id: CatalogId, session: Session, admin: DepartmentAdmin):
    await delete_catalog_item(session, Skill, admin.id, item_id)
    return Response(status_code=204)


@router.get("/interests", response_model=list[InterestOut])
async def list_interests(session: Session, user: CurrentUser):
    return list(await session.scalars(select(Interest).order_by(Interest.id)))


@router.post("/interests", response_model=InterestOut, status_code=201)
async def create_interest(data: InterestWrite, session: Session, admin: DepartmentAdmin):
    return await save_catalog_item(session, Interest, admin.id, data.model_dump())


@router.put("/interests/{item_id}", response_model=InterestOut)
async def update_interest(item_id: CatalogId, data: InterestWrite, session: Session, admin: DepartmentAdmin):
    return await save_catalog_item(session, Interest, admin.id, data.model_dump(), item_id)


@router.delete("/interests/{item_id}", status_code=204)
async def delete_interest(item_id: CatalogId, session: Session, admin: DepartmentAdmin):
    await delete_catalog_item(session, Interest, admin.id, item_id)
    return Response(status_code=204)
