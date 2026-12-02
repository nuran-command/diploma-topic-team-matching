from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.default_catalogs import DEFAULT_INTERESTS, DEFAULT_SKILLS
from app.models import Interest, Skill, User
from app.services.roles import verify_administrator


async def lock_catalogs(session: AsyncSession):
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext('diploma.catalogs'))"))


async def seed_catalogs(session: AsyncSession):
    await lock_catalogs(session)
    if await session.scalar(select(Skill.id).limit(1)) is None:
        session.add_all(Skill(name=name, category=category) for name, category in DEFAULT_SKILLS)
    if await session.scalar(select(Interest.id).limit(1)) is None:
        session.add_all(Interest(name=name) for name in DEFAULT_INTERESTS)
    await session.commit()


async def lock_catalog_editor(session: AsyncSession, actor_id: int):
    await lock_catalogs(session)
    await session.scalar(select(User.id).where(User.id == actor_id).with_for_update(read=True))
    await verify_administrator(session, actor_id)


async def save_catalog_item(session: AsyncSession, model, actor_id: int, values: dict, item_id: int | None = None):
    await lock_catalog_editor(session, actor_id)
    if item_id is None:
        item = model(**values)
        session.add(item)
    else:
        item = await session.scalar(select(model).where(model.id == item_id).with_for_update())
        if item is None:
            raise HTTPException(status_code=404, detail="Catalog item not found")
        for field, value in values.items():
            setattr(item, field, value)
    try:
        await session.commit()
    except IntegrityError as exception:
        await session.rollback()
        if getattr(exception.orig, "sqlstate", None) == "23505":
            raise HTTPException(status_code=409, detail="A catalog item with this name already exists")
        raise
    return item


async def delete_catalog_item(session: AsyncSession, model, actor_id: int, item_id: int):
    await lock_catalog_editor(session, actor_id)
    item = await session.scalar(select(model).where(model.id == item_id).with_for_update())
    if item is None:
        raise HTTPException(status_code=404, detail="Catalog item not found")
    await session.delete(item)
    try:
        await session.commit()
    except IntegrityError as exception:
        await session.rollback()
        if getattr(exception.orig, "sqlstate", None) == "23503":
            raise HTTPException(status_code=409, detail="This catalog item is in use")
        raise


async def validate_profile_catalogs(session: AsyncSession, skill_ids: list[int], interest_ids: list[int]):
    for model, requested, label in ((Skill, skill_ids, "skill"), (Interest, interest_ids, "interest")):
        if not requested:
            continue
        query = select(model.id).where(model.id.in_(requested)).order_by(model.id).with_for_update(read=True, key_share=True)
        existing = set(await session.scalars(query))
        missing = sorted(set(requested) - existing)
        if missing:
            raise HTTPException(status_code=422, detail=f"Unknown {label} IDs: {missing}")
