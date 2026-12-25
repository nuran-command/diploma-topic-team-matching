import asyncio
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Application, StudentProfile, SupervisorProfile, Team, TeamMember, Topic, User
from app.models.enums import ApplicationStatus, DevelopmentRole, InvitationStatus, TeamStatus, TopicStatus, UserRole
from app.services.quotas import set_quota
from tests.helpers import authorization


@pytest_asyncio.fixture
async def allocation_data(session, actors):
    supervisor = actors[UserRole.SUPERVISOR]
    quota = await session.get(SupervisorProfile, supervisor.id)
    quota.max_teams = 3
    other = User(email="second-supervisor@astanait.edu.kz", full_name="Second supervisor", hashed_password="hash", role=UserRole.SUPERVISOR)
    students = [actors[UserRole.STUDENT], *[User(email=f"student-{i}@astanait.edu.kz", full_name=f"Student {i}", hashed_password="hash", role=UserRole.STUDENT) for i in range(4)]]
    session.add_all([other, *students[1:]])
    await session.flush()
    session.add(SupervisorProfile(user_id=other.id, max_teams=2))
    profiles = [StudentProfile(user_id=user.id, student_id=f"STUDENT-{index}", primary_role=DevelopmentRole.BACKEND) for index, user in enumerate(students[:4])]
    session.add_all(profiles)
    await session.flush()
    topics = [Topic(supervisor_id=supervisor.id, title=f"Topic {index}", description="Test", expected_deliverables="Test", status=status) for index, status in enumerate((TopicStatus.ALLOCATED, TopicStatus.AVAILABLE, TopicStatus.ARCHIVED))]
    topics.append(Topic(supervisor_id=other.id, title="Other topic", description="Test", expected_deliverables="Test"))
    teams = [Team(name="Approved team", leader_id=profiles[0].id, status=TeamStatus.APPROVED), Team(name="Pending team", leader_id=profiles[2].id, status=TeamStatus.LOCKED)]
    session.add_all([*topics, *teams])
    await session.flush()
    session.add_all([
        TeamMember(team_id=teams[0].id, profile_id=profiles[0].id, role_in_team=DevelopmentRole.BACKEND, invitation_status=InvitationStatus.ACCEPTED),
        TeamMember(team_id=teams[0].id, profile_id=profiles[1].id, role_in_team=DevelopmentRole.FRONTEND, invitation_status=InvitationStatus.ACCEPTED),
        TeamMember(team_id=teams[1].id, profile_id=profiles[2].id, role_in_team=DevelopmentRole.BACKEND, invitation_status=InvitationStatus.ACCEPTED),
        TeamMember(team_id=teams[1].id, profile_id=profiles[3].id, role_in_team=DevelopmentRole.FRONTEND, invitation_status=InvitationStatus.INVITED),
    ])
    now = datetime.now(timezone.utc)
    session.add_all([
        Application(team_id=teams[0].id, topic_id=topics[0].id, justification="Approved", status=ApplicationStatus.APPROVED, submitted_at=now, decided_at=now),
        Application(team_id=teams[1].id, topic_id=topics[1].id, justification="Pending"),
        *[Application(team_id=teams[0].id, topic_id=topics[1].id, justification="Rejected", status=ApplicationStatus.REJECTED, feedback="Change scope", submitted_at=now, decided_at=now) for _ in range(2)],
    ])
    await session.commit()
    return {"supervisor_id": supervisor.id, "other_supervisor_id": other.id, "topic_id": topics[0].id}


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, *UserRole])
@pytest.mark.parametrize("endpoint", ["list", "get", "set", "statistics"])
async def test_quota_and_statistics_access(client, actors, role, endpoint):
    supervisor_id = actors[UserRole.SUPERVISOR].id
    path = {"list": "/api/v1/admin/supervisors", "get": f"/api/v1/admin/supervisors/{supervisor_id}/quota", "set": f"/api/v1/admin/supervisors/{supervisor_id}/quota", "statistics": "/api/v1/admin/allocations/statistics"}[endpoint]
    headers = authorization(actors[role]) if role else {}
    response = await client.put(path, json={"max_teams": 2}, headers=headers) if endpoint == "set" else await client.get(path, headers=headers)
    assert response.status_code == (401 if role is None else 200 if role == UserRole.DEPARTMENT_ADMIN else 403)


@pytest.mark.asyncio
async def test_only_approved_applications_consume_capacity(client, actors, allocation_data):
    headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    response = await client.get(f"/api/v1/admin/supervisors/{allocation_data['supervisor_id']}/quota", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["topics_count"] == 3
    assert data["pending_applications"] == 1
    assert data["approved_teams"] == 1
    assert data["max_teams"] == 3 and data["remaining_teams"] == 2
    topics = await client.get(f"/api/v1/topics/{allocation_data['topic_id']}", headers=authorization(actors[UserRole.STUDENT]))
    assert topics.json()["supervisor"]["remaining_teams"] == 2


@pytest.mark.asyncio
async def test_quota_cannot_be_below_approved_team_count(client, actors, allocation_data):
    headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    path = f"/api/v1/admin/supervisors/{allocation_data['supervisor_id']}/quota"
    assert (await client.put(path, json={"max_teams": 0}, headers=headers)).status_code == 409
    assert (await client.get(path, headers=headers)).json()["max_teams"] == 3
    response = await client.put(path, json={"max_teams": 1}, headers=headers)
    assert response.status_code == 200
    assert response.json()["remaining_teams"] == 0
    assert response.json()["pending_applications"] == 1
    other_path = f"/api/v1/admin/supervisors/{allocation_data['other_supervisor_id']}/quota"
    assert (await client.put(other_path, json={"max_teams": 0}, headers=headers)).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [-1, True, "3", 1.5, 2147483648, None])
async def test_quota_validation(client, actors, value):
    response = await client.put(f"/api/v1/admin/supervisors/{actors[UserRole.SUPERVISOR].id}/quota", json={"max_teams": value}, headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_quota_target_must_be_supervisor(client, session, actors):
    headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    student_id = actors[UserRole.STUDENT].id
    for user_id in (student_id, 2147483647):
        path = f"/api/v1/admin/supervisors/{user_id}/quota"
        assert (await client.get(path, headers=headers)).status_code == 404
        assert (await client.put(path, json={"max_teams": 3}, headers=headers)).status_code == 404
    assert await session.get(SupervisorProfile, student_id) is None


@pytest.mark.asyncio
async def test_allocation_statistics_do_not_double_count(client, actors, allocation_data):
    response = await client.get("/api/v1/admin/allocations/statistics", headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 200
    assert response.json() == {
        "total_students": 5, "total_supervisors": 2, "total_teams": 2,
        "approved_teams": 1, "pending_applications": 1,
        "students_in_teams": 3, "students_without_team": 2,
        "allocated_students": 2, "unallocated_students": 3, "allocation_percentage": 40.0,
        "total_topics": 4, "available_topics": 2, "allocated_topics": 1, "archived_topics": 1,
        "total_supervisor_capacity": 5, "remaining_supervisor_capacity": 4, "supervisors_at_capacity": 0,
    }
    overview = (await client.get("/api/v1/admin/supervisors", headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))).json()
    assert len(overview) == 2
    assert sum(item["approved_teams"] for item in overview) == 1


@pytest.mark.asyncio
async def test_empty_cohort_statistics(client, session):
    admin = User(email="admin@astanait.edu.kz", full_name="Admin", hashed_password="hash", role=UserRole.DEPARTMENT_ADMIN)
    session.add(admin)
    await session.commit()
    response = await client.get("/api/v1/admin/allocations/statistics", headers=authorization(admin))
    assert response.status_code == 200
    assert all(value == 0 for value in response.json().values())


@pytest.mark.asyncio
async def test_quota_reduction_reads_committed_count_after_lock(isolated_sessions):
    async with isolated_sessions() as session:
        admin = User(email="admin@astanait.edu.kz", full_name="Admin", hashed_password="hash", role=UserRole.DEPARTMENT_ADMIN)
        supervisor = User(email="supervisor@astanait.edu.kz", full_name="Supervisor", hashed_password="hash", role=UserRole.SUPERVISOR)
        student = User(email="student@astanait.edu.kz", full_name="Student", hashed_password="hash", role=UserRole.STUDENT)
        session.add_all([admin, supervisor, student])
        await session.flush()
        session.add(SupervisorProfile(user_id=supervisor.id, max_teams=1))
        profile = StudentProfile(user_id=student.id, student_id="TEST", primary_role=DevelopmentRole.BACKEND)
        session.add(profile)
        await session.flush()
        topic = Topic(supervisor_id=supervisor.id, title="Test", description="Test", expected_deliverables="Test")
        team = Team(name="Test", leader_id=profile.id)
        session.add_all([topic, team])
        await session.commit()
        admin_id, supervisor_id, topic_id, team_id = admin.id, supervisor.id, topic.id, team.id

    locked, release = asyncio.Event(), asyncio.Event()

    async def write_approved_fixture():
        async with isolated_sessions() as session:
            await session.scalar(select(SupervisorProfile).where(SupervisorProfile.user_id == supervisor_id).with_for_update())
            locked.set()
            await release.wait()
            now = datetime.now(timezone.utc)
            session.add(Application(team_id=team_id, topic_id=topic_id, justification="Approved fixture", status=ApplicationStatus.APPROVED, submitted_at=now, decided_at=now))
            (await session.get(Topic, topic_id)).status = TopicStatus.ALLOCATED
            (await session.get(Team, team_id)).status = TeamStatus.APPROVED
            await session.commit()

    async def reduce():
        async with isolated_sessions() as session:
            try:
                await set_quota(session, admin_id, supervisor_id, 0)
                return 200
            except HTTPException as error:
                return error.status_code

    approval = asyncio.create_task(write_approved_fixture())
    await asyncio.wait_for(locked.wait(), 5)
    reduction = asyncio.create_task(reduce())
    await asyncio.sleep(0)
    release.set()
    results = await asyncio.wait_for(asyncio.gather(approval, reduction), 10)
    assert results[1] == 409
    async with isolated_sessions() as session:
        assert (await session.get(SupervisorProfile, supervisor_id)).max_teams == 1
