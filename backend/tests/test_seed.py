import asyncio

import pytest
from sqlalchemy import func, select

from app.core.demo_data import DEMO_DOMAIN, DEMO_PASSWORDS, DEMO_STUDENTS, DEMO_SUPERVISORS
from app.core.security import verify_password
from app.models import Application, Interest, Skill, StudentProfile, StudyProgram, SupervisorProfile, Team, TeamMember, Topic, User
from app.models.enums import ApplicationStatus, InvitationStatus, TeamStatus, TopicStatus, UserRole
from app.seed import seed_demo
from app.services.applications import decide_application
from tests.helpers import authorization


async def counts(session):
    return {model.__tablename__: await session.scalar(select(func.count()).select_from(model)) for model in (User, StudentProfile, SupervisorProfile, Skill, Interest, Topic, Team, TeamMember, Application)}


@pytest.mark.asyncio
async def test_demo_dataset_login_and_idempotence(client, session):
    assert "Created demo dataset" in await seed_demo(session)
    initial = await counts(session)
    assert initial == dict(users=14, student_profiles=10, supervisor_profiles=3, skills=22, interests=8, topics=6, teams=2, team_members=5, applications=1)
    assert "already exists" in await seed_demo(session)
    assert await counts(session) == initial
    users = list(await session.scalars(select(User).order_by(User.id)))
    hashes = [user.hashed_password for user in users]
    assert len(set(hashes)) == 14
    assert set(await session.scalars(select(StudentProfile.primary_role))) == {item[2] for item in DEMO_STUDENTS}
    assert sorted(await session.scalars(select(SupervisorProfile.max_teams))) == [1, 2, 3]
    student = next(user for user in users if user.role == UserRole.STUDENT)
    cards = await client.get("/api/v1/supervisors", headers=authorization(student))
    assert cards.status_code == 200 and cards.json()["total"] == 3
    assert all(item["bio"] and item["department"] and item["interests"] for item in cards.json()["items"])
    assert set(await session.scalars(select(StudyProgram.code).join(StudentProfile, StudentProfile.program_id == StudyProgram.id))) == {"SE", "CS", "IT"}
    for user in users:
        assert verify_password(DEMO_PASSWORDS[user.role], user.hashed_password)
        response = await client.post("/api/v1/auth/login", json={"email": user.email, "password": DEMO_PASSWORDS[user.role]})
        assert response.status_code == 200
    for login in ("demo.student.fullstack", "demo.student.backend"):
        user = await session.scalar(select(User).where(User.email == f"{login}@{DEMO_DOMAIN}"))
        response = await client.get("/api/v1/recommendations/topics", headers=authorization(user))
        assert response.status_code == 200 and response.json()["total"] == 6
    student = await session.scalar(select(User).where(User.email == f"demo.student.ml@{DEMO_DOMAIN}"))
    inbox = await client.get("/api/v1/invitations?status=INVITED", headers=authorization(student))
    assert inbox.json()["total"] == 1
    assert (await client.post(f"/api/v1/invitations/{inbox.json()['items'][0]['id']}/accept", headers=authorization(student))).status_code == 200
    supervisor = await session.scalar(select(User).where(User.email == f"{DEMO_SUPERVISORS[1][0]}@{DEMO_DOMAIN}"))
    pending = await client.get("/api/v1/applications?status=PENDING", headers=authorization(supervisor))
    assert pending.json()["total"] == 1


@pytest.mark.asyncio
async def test_repeat_seed_preserves_decisions_and_quota(session):
    await seed_demo(session)
    application_id = await session.scalar(select(Application.id))
    supervisor_id = await session.scalar(select(User.id).where(User.email == f"{DEMO_SUPERVISORS[1][0]}@{DEMO_DOMAIN}"))
    await decide_application(session, supervisor_id, application_id, True, "Demo approval")
    quota = await session.get(SupervisorProfile, supervisor_id)
    quota.max_teams = 4
    await session.commit()
    await seed_demo(session)
    assert (await session.get(Application, application_id)).status == ApplicationStatus.APPROVED
    assert (await session.get(SupervisorProfile, supervisor_id)).max_teams == 4
    assert await session.scalar(select(func.count()).select_from(Team).where(Team.status == TeamStatus.APPROVED)) == 1
    assert await session.scalar(select(func.count()).select_from(Topic).where(Topic.status == TopicStatus.ALLOCATED)) == 1
    assert await session.scalar(select(func.count()).select_from(Application)) == 1


@pytest.mark.asyncio
async def test_seed_refuses_existing_accounts_without_privilege_changes(session, actors):
    original = await counts(session)
    with pytest.raises(RuntimeError, match="empty user database"):
        await seed_demo(session)
    assert await counts(session) == original
    assert await session.scalar(select(func.count()).select_from(User).where(User.role == UserRole.DEPARTMENT_ADMIN)) == 1


@pytest.mark.asyncio
async def test_seed_failure_is_atomic(session, monkeypatch):
    from app import seed

    def fail_hash(password):
        raise RuntimeError("Test hashing failure")

    monkeypatch.setattr(seed, "hash_password", fail_hash)
    with pytest.raises(RuntimeError, match="Test hashing failure"):
        await seed_demo(session)
    assert all(value == 0 for value in (await counts(session)).values())


@pytest.mark.asyncio
async def test_seed_reuses_partial_catalog_without_changing_labels(session):
    skill = Skill(name="PYTHON", category="Existing category")
    interest = Interest(name="web systems")
    session.add_all([skill, interest])
    await session.commit()
    skill_id, interest_id = skill.id, interest.id
    await seed_demo(session)
    assert (await counts(session))["skills"] == 22
    assert (await counts(session))["interests"] == 8
    assert (await session.get(Skill, skill_id)).category == "Existing category"
    assert (await session.get(Skill, skill_id)).name == "PYTHON"
    assert (await session.get(Interest, interest_id)).name == "web systems"


@pytest.mark.asyncio
async def test_concurrent_demo_seed_has_no_duplicates(isolated_sessions):
    async def run():
        async with isolated_sessions() as session:
            return await seed_demo(session)

    results = await asyncio.wait_for(asyncio.gather(run(), run()), 20)
    assert sum("Created demo dataset" in result for result in results) == 1
    async with isolated_sessions() as session:
        assert (await counts(session))["users"] == 14
        assert await session.scalar(select(func.count()).select_from(TeamMember).where(TeamMember.invitation_status == InvitationStatus.INVITED)) == 1
