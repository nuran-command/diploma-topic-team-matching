import asyncio
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import delete, func, select

from app.core.default_catalogs import DEFAULT_INTERESTS, DEFAULT_SKILLS
from app.models import Interest, Skill, StudentInterest, StudentProfile, StudentSkill
from app.models.enums import DevelopmentRole, UserRole
from app.services.catalogs import seed_catalogs
from tests.helpers import authorization


@pytest.mark.asyncio
@pytest.mark.parametrize("catalog", ["skills", "interests"])
@pytest.mark.parametrize("role", [None, *UserRole])
async def test_catalog_lists_require_authentication(client, actors, catalog_items, catalog, role):
    response = await client.get(f"/api/v1/{catalog}", headers=authorization(actors[role]) if role else {})
    assert response.status_code == (200 if role else 401)
    if role:
        assert [item["id"] for item in response.json()] == catalog_items[catalog]


@pytest.mark.asyncio
@pytest.mark.parametrize("catalog", ["skills", "interests"])
@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
@pytest.mark.parametrize("role", [None, *UserRole])
async def test_catalog_management_access_matrix(client, session, actors, catalog_items, catalog, method, role):
    model = Skill if catalog == "skills" else Interest
    item_id = catalog_items[catalog][0]
    payload = {"name": " Updated name "}
    if catalog == "skills":
        payload["category"] = " New category "
    path = f"/api/v1/{catalog}" + (f"/{item_id}" if method != "POST" else "")
    response = await client.request(method, path, json=payload if method != "DELETE" else None, headers=authorization(actors[role]) if role else {})
    expected = 401 if role is None else 403 if role != UserRole.DEPARTMENT_ADMIN else {"POST": 201, "PUT": 200, "DELETE": 204}[method]
    assert response.status_code == expected
    if expected in (200, 201):
        assert response.json()["name"] == "Updated name"
    if expected == 204:
        assert await session.get(model, item_id) is None
    elif expected in (401, 403):
        assert len(list(await session.scalars(select(model.id)))) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("catalog", ["skills", "interests"])
@pytest.mark.parametrize("method", ["POST", "PUT"])
async def test_catalog_duplicates_are_case_insensitive(client, actors, catalog_items, catalog, method):
    payload = {"name": "PYTHON" if catalog == "skills" else "DATA SCIENCE"}
    if catalog == "skills":
        payload["category"] = "Backend"
    path = f"/api/v1/{catalog}" + (f"/{catalog_items[catalog][1]}" if method == "PUT" else "")
    response = await client.request(method, path, json=payload, headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("catalog", ["skills", "interests"])
@pytest.mark.parametrize("name", [" ", "x" * 101, "Invalid\x00name"])
async def test_catalog_name_validation(client, actors, catalog, name):
    payload = {"name": name, **({"category": "Backend"} if catalog == "skills" else {})}
    response = await client.post(f"/api/v1/{catalog}", json=payload, headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("catalog", ["skills", "interests"])
async def test_used_catalog_item_cannot_be_deleted(client, session, actors, catalog_items, catalog):
    profile = StudentProfile(user_id=actors[UserRole.STUDENT].id, student_id="SE-2402-01", primary_role=DevelopmentRole.BACKEND)
    session.add(profile)
    await session.flush()
    item_id = catalog_items[catalog][0]
    if catalog == "skills":
        session.add(StudentSkill(profile_id=profile.id, skill_id=item_id, proficiency_level=4))
    else:
        session.add(StudentInterest(profile_id=profile.id, interest_id=item_id))
    await session.commit()
    response = await client.delete(f"/api/v1/{catalog}/{item_id}", headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 409
    assert await session.get(Skill if catalog == "skills" else Interest, item_id) is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("catalog", ["skills", "interests"])
async def test_missing_catalog_item_returns_404(client, actors, catalog):
    headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    payload = {"name": "New item", **({"category": "Backend"} if catalog == "skills" else {})}
    assert (await client.put(f"/api/v1/{catalog}/2147483647", json=payload, headers=headers)).status_code == 404
    assert (await client.delete(f"/api/v1/{catalog}/2147483647", headers=headers)).status_code == 404


@pytest.mark.asyncio
async def test_default_catalogs_are_idempotent(session):
    await seed_catalogs(session)
    first_skills = list(await session.execute(select(Skill.id, Skill.name).order_by(Skill.id)))
    first_interests = list(await session.execute(select(Interest.id, Interest.name).order_by(Interest.id)))
    assert len(first_skills) == len(DEFAULT_SKILLS)
    assert len(first_interests) == len(DEFAULT_INTERESTS)
    await seed_catalogs(session)
    assert list(await session.execute(select(Skill.id, Skill.name).order_by(Skill.id))) == first_skills
    assert list(await session.execute(select(Interest.id, Interest.name).order_by(Interest.id))) == first_interests


@pytest.mark.asyncio
async def test_default_seed_preserves_partial_catalogs(session):
    skill = Skill(name="Custom skill", category="Custom category")
    session.add(skill)
    await session.commit()
    await seed_catalogs(session)
    assert list(await session.scalars(select(Skill.name))) == ["Custom skill"]
    assert await session.scalar(select(func.count()).select_from(Interest)) == len(DEFAULT_INTERESTS)
    first_interest = await session.scalar(select(Interest.id).order_by(Interest.id).limit(1))
    await session.execute(delete(Interest).where(Interest.id == first_interest))
    await session.commit()
    await seed_catalogs(session)
    assert await session.scalar(select(func.count()).select_from(Interest)) == len(DEFAULT_INTERESTS) - 1


@pytest.mark.asyncio
async def test_startup_seeds_catalogs(session, monkeypatch):
    from app import main

    @asynccontextmanager
    async def sessions():
        yield session

    monkeypatch.setattr(main, "session_factory", sessions)
    async with main.app.router.lifespan_context(main.app):
        assert await session.scalar(select(func.count()).select_from(Skill)) == len(DEFAULT_SKILLS)
        assert await session.scalar(select(func.count()).select_from(Interest)) == len(DEFAULT_INTERESTS)


@pytest.mark.asyncio
async def test_concurrent_default_seed_has_no_duplicates(isolated_sessions):
    async def seed():
        async with isolated_sessions() as session:
            await seed_catalogs(session)

    await asyncio.gather(seed(), seed())
    async with isolated_sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Skill)) == len(DEFAULT_SKILLS)
        assert await session.scalar(select(func.count()).select_from(Interest)) == len(DEFAULT_INTERESTS)
