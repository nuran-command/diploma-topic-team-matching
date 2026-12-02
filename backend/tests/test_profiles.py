import asyncio

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import Interest, Skill, StudentInterest, StudentProfile, StudentSkill, SupervisorProfile, User
from app.models.enums import DevelopmentRole, UserRole
from app.schemas.profiles import ProfileWrite
from app.services.profiles import save_profile
from app.services.roles import change_user_role
from tests.helpers import authorization


@pytest.fixture
def profile_data(catalog_items):
    return {
        "student_id": "SE-2402-01",
        "primary_role": "BACKEND",
        "gpa": 3.5,
        "bio": "Interested in web systems",
        "preferred_methodologies": "Scrum",
        "skills": [{"skill_id": catalog_items["skills"][0], "proficiency": 4}],
        "interest_ids": [catalog_items["interests"][0]],
    }


@pytest_asyncio.fixture
async def saved_profile(client, actors, profile_data):
    response = await client.put("/api/v1/profiles/me", json=profile_data, headers=authorization(actors[UserRole.STUDENT]))
    assert response.status_code == 200
    return response.json()


@pytest.mark.asyncio
async def test_profile_creation_and_get_me(client, session, actors, profile_data):
    student = actors[UserRole.STUDENT]
    headers = authorization(student)
    assert (await client.get("/api/v1/profiles/me", headers=headers)).status_code == 404
    response = await client.put("/api/v1/profiles/me", json=profile_data, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == student.id
    assert data["student_id"] == profile_data["student_id"]
    assert data["primary_role"] == "BACKEND" and data["gpa"] == 3.5
    assert data["skills"][0]["proficiency"] == 4
    assert data["skills"][0]["name"] == "Python"
    assert data["interests"][0]["name"] == "Data Science"
    assert (await client.get("/api/v1/profiles/me", headers=headers)).json() == data
    assert await session.scalar(select(StudentSkill.proficiency_level)) == 4


@pytest.mark.asyncio
async def test_put_replaces_associations_atomically(client, session, actors, catalog_items, profile_data, saved_profile):
    headers = authorization(actors[UserRole.STUDENT])
    changed = {**profile_data, "primary_role": "FRONTEND", "skills": [{"skill_id": catalog_items["skills"][1], "proficiency": 5}], "interest_ids": [catalog_items["interests"][1]]}
    first = await client.put("/api/v1/profiles/me", json=changed, headers=headers)
    second = await client.put("/api/v1/profiles/me", json=changed, headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert first.json()["skills"][0]["name"] == "React"
    assert first.json()["interests"][0]["name"] == "Web Systems"
    assert await session.scalar(select(func.count()).select_from(StudentProfile)) == 1
    assert await session.scalar(select(func.count()).select_from(StudentSkill)) == 1
    assert await session.scalar(select(func.count()).select_from(StudentInterest)) == 1
    cleared = await client.put("/api/v1/profiles/me", json={"student_id": profile_data["student_id"], "primary_role": "ML"}, headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["skills"] == cleared.json()["interests"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("level", [0, 6, 1.5, "3", True, None])
async def test_profile_proficiency_validation(client, session, actors, profile_data, level):
    data = {**profile_data, "skills": [{**profile_data["skills"][0], "proficiency": level}]}
    response = await client.put("/api/v1/profiles/me", json=data, headers=authorization(actors[UserRole.STUDENT]))
    assert response.status_code == 422
    assert await session.scalar(select(StudentProfile.id)) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["skills", "interest_ids"])
async def test_duplicate_profile_associations_are_rejected(client, session, actors, profile_data, field):
    data = {**profile_data, field: profile_data[field] * 2}
    response = await client.put("/api/v1/profiles/me", json=data, headers=authorization(actors[UserRole.STUDENT]))
    assert response.status_code == 422
    assert await session.scalar(select(StudentProfile.id)) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    {"primary_role": "UNKNOWN"},
    {"student_id": " "},
    {"student_id": "Invalid\x00id"},
    {"bio": "Invalid\x00bio"},
    {"gpa": -1},
    {"user_id": 100},
    {"role": "DEPARTMENT_ADMIN"},
    {"interest_ids": [True]},
])
async def test_profile_field_validation(client, actors, profile_data, changes):
    response = await client.put("/api/v1/profiles/me", json={**profile_data, **changes}, headers=authorization(actors[UserRole.STUDENT]))
    assert response.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["skills", "interest_ids"])
async def test_unknown_catalog_ids_do_not_change_existing_profile(client, actors, profile_data, saved_profile, field):
    headers = authorization(actors[UserRole.STUDENT])
    values = [{"skill_id": 2147483647, "proficiency": 4}] if field == "skills" else [2147483647]
    response = await client.put("/api/v1/profiles/me", json={**profile_data, field: values}, headers=headers)
    assert response.status_code == 422
    assert (await client.get("/api/v1/profiles/me", headers=headers)).json() == saved_profile


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, *UserRole])
async def test_own_profile_access_matrix(client, actors, profile_data, role):
    headers = authorization(actors[role]) if role else {}
    expected = 401 if role is None else 200 if role == UserRole.STUDENT else 403
    response = await client.put("/api/v1/profiles/me", json=profile_data, headers=headers)
    assert response.status_code == expected
    response = await client.get("/api/v1/profiles/me", headers=headers)
    assert response.status_code == expected


@pytest.mark.asyncio
async def test_students_only_update_their_own_profile(client, session, actors, profile_data, saved_profile):
    other = User(email="other-student@astanait.edu.kz", full_name="Other student", hashed_password="test-hash", role=UserRole.STUDENT)
    session.add(other)
    await session.commit()
    first_headers, other_headers = authorization(actors[UserRole.STUDENT]), authorization(other)
    duplicate = await client.put("/api/v1/profiles/me", json=profile_data, headers=other_headers)
    assert duplicate.status_code == 409
    assert (await client.get("/api/v1/profiles/me", headers=first_headers)).json() == saved_profile
    changed = await client.put("/api/v1/profiles/me", json={**profile_data, "student_id": "SE-2402-02", "primary_role": "FULLSTACK"}, headers=other_headers)
    assert changed.status_code == 200
    assert changed.json()["user_id"] == other.id
    assert (await client.get("/api/v1/profiles/me", headers=first_headers)).json() == saved_profile
    assert (await client.put(f"/api/v1/profiles/{saved_profile['user_id']}", json=profile_data, headers=other_headers)).status_code == 405


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, *UserRole])
async def test_profile_directory_access_and_privacy(client, actors, saved_profile, role):
    headers = authorization(actors[role]) if role else {}
    response = await client.get("/api/v1/profiles", headers=headers)
    detail = await client.get(f"/api/v1/profiles/{saved_profile['user_id']}", headers=headers)
    assert response.status_code == detail.status_code == (200 if role else 401)
    if role:
        assert response.json()["total"] == 1
        public = response.json()["items"][0]
        assert detail.json() == public
        assert public["skills"] == saved_profile["skills"]
        assert not {"student_id", "gpa", "email", "hashed_password", "password"} & set(public)


@pytest.mark.asyncio
async def test_profile_directory_filters_and_paginates(client, session, actors, saved_profile):
    other = User(email="frontend@astanait.edu.kz", full_name="Frontend student", hashed_password="test-hash", role=UserRole.STUDENT)
    session.add(other)
    await session.flush()
    session.add(StudentProfile(user_id=other.id, student_id="FRONTEND-01", primary_role=DevelopmentRole.FRONTEND))
    await session.commit()
    headers = authorization(actors[UserRole.STUDENT])
    filtered = await client.get("/api/v1/profiles?primary_role=FRONTEND", headers=headers)
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["user_id"] == other.id
    page = await client.get("/api/v1/profiles?limit=1&offset=1", headers=headers)
    assert page.status_code == 200
    assert page.json()["total"] == 2 and len(page.json()["items"]) == 1
    assert (await client.get("/api/v1/profiles?limit=101", headers=headers)).status_code == 422
    assert (await client.get("/api/v1/profiles?offset=-1", headers=headers)).status_code == 422
    assert (await client.get("/api/v1/profiles/2147483647", headers=headers)).status_code == 404


@pytest.mark.asyncio
async def test_catalog_renaming_preserves_profile_references(client, actors, catalog_items, saved_profile):
    admin_headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    response = await client.put(f"/api/v1/skills/{catalog_items['skills'][0]}", json={"name": "Python 3", "category": "Programming"}, headers=admin_headers)
    assert response.status_code == 200
    response = await client.put(f"/api/v1/interests/{catalog_items['interests'][0]}", json={"name": "Applied Data Science"}, headers=admin_headers)
    assert response.status_code == 200
    profile = (await client.get("/api/v1/profiles/me", headers=authorization(actors[UserRole.STUDENT]))).json()
    assert profile["skills"][0]["skill_id"] == catalog_items["skills"][0]
    assert profile["skills"][0]["name"] == "Python 3"
    assert profile["interests"][0]["name"] == "Applied Data Science"


@pytest.mark.asyncio
async def test_concurrent_profile_replacements_remain_consistent(isolated_sessions):
    async with isolated_sessions() as session:
        user = User(email="parallel@astanait.edu.kz", full_name="Parallel student", hashed_password="test-hash", role=UserRole.STUDENT)
        skills = [Skill(name="Python", category="Backend"), Skill(name="React", category="Frontend")]
        interests = [Interest(name="Data"), Interest(name="Web")]
        session.add_all([user, *skills, *interests])
        await session.commit()
        user_id = user.id
        payloads = [ProfileWrite(student_id="PARALLEL", primary_role=role, skills=[{"skill_id": skill.id, "proficiency": level}], interest_ids=[interest.id]) for role, skill, interest, level in zip((DevelopmentRole.BACKEND, DevelopmentRole.FRONTEND), skills, interests, (2, 5))]

    async def save(data):
        async with isolated_sessions() as session:
            return await save_profile(session, user_id, data)

    assert len(await asyncio.gather(*(save(data) for data in payloads))) == 2
    async with isolated_sessions() as session:
        profiles = list(await session.scalars(select(StudentProfile)))
        assert len(profiles) == 1
        expected = next(data for data in payloads if data.primary_role == profiles[0].primary_role)
        assert list(await session.execute(select(StudentSkill.skill_id, StudentSkill.proficiency_level))) == [(expected.skills[0].skill_id, expected.skills[0].proficiency)]
        assert list(await session.scalars(select(StudentInterest.interest_id))) == expected.interest_ids


@pytest.mark.asyncio
async def test_profile_creation_and_role_change_cannot_create_inconsistent_account(isolated_sessions):
    async with isolated_sessions() as session:
        admin = User(email="admin@astanait.edu.kz", full_name="Admin", hashed_password="hash", role=UserRole.DEPARTMENT_ADMIN)
        student = User(email="student@astanait.edu.kz", full_name="Student", hashed_password="hash", role=UserRole.STUDENT)
        session.add_all([admin, student])
        await session.commit()
        admin_id, user_id = admin.id, student.id

    async def create_profile():
        async with isolated_sessions() as session:
            try:
                await save_profile(session, user_id, ProfileWrite(student_id="RACE", primary_role=DevelopmentRole.BACKEND))
                return 200
            except HTTPException as error:
                return error.status_code

    async def promote():
        async with isolated_sessions() as session:
            try:
                await change_user_role(session, admin_id, user_id, UserRole.SUPERVISOR)
                return 200
            except HTTPException as error:
                return error.status_code

    assert sorted(await asyncio.gather(create_profile(), promote())) in ([200, 403], [200, 409])
    async with isolated_sessions() as session:
        user = await session.get(User, user_id)
        profile = await session.scalar(select(StudentProfile.id).where(StudentProfile.user_id == user_id))
        quota = await session.get(SupervisorProfile, user_id)
        assert (profile is not None) == (user.role == UserRole.STUDENT)
        assert (quota is not None) == (user.role == UserRole.SUPERVISOR)
