import asyncio

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text

from app.core.database import get_session
from app.main import app
from app.models import Application, Interest, StudentProfile, SupervisorInterest, SupervisorProfile, Team, TeamMember, Topic, User
from app.models.enums import ApplicationStatus, InvitationStatus, TeamStatus, TopicStatus, UserRole
from tests.helpers import authorization
from tests.workflow_helpers import create, invite, submit, workflow_cohort
from tests.program_helpers import study_program_id


@pytest_asyncio.fixture
async def concurrent_workflow(isolated_sessions):
    async with isolated_sessions() as session:
        data = await workflow_cohort(session)
        admin = User(email="flow-admin@astanait.edu.kz", full_name="Admin", hashed_password="hash", role=UserRole.DEPARTMENT_ADMIN)
        session.add(admin)
        await session.commit()
        data["admin_headers"] = authorization(admin)

    async def independent_session():
        async with isolated_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = independent_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, data, isolated_sessions
    finally:
        app.dependency_overrides.pop(get_session, None)


async def wait_for_blocked_requests(sessions, count):
    async def observe():
        async with sessions() as session:
            while True:
                await session.execute(text("SELECT pg_stat_clear_snapshot()"))
                blocked = await session.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock' AND query LIKE '%FOR UPDATE%'"))
                if blocked >= count:
                    return
                await asyncio.sleep(0.01)
    await asyncio.wait_for(observe(), 5)


async def compete(sessions, lock_query, requests, ordered=False):
    tasks = []
    try:
        async with sessions() as coordinator:
            await coordinator.scalar(lock_query.with_for_update())
            for index, request in enumerate(requests):
                tasks.append(asyncio.create_task(request()))
                if ordered:
                    await wait_for_blocked_requests(sessions, index + 1)
            if not ordered:
                await wait_for_blocked_requests(sessions, len(tasks))
            await coordinator.commit()
        return await asyncio.wait_for(asyncio.gather(*tasks), 10)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


@pytest.mark.asyncio
async def test_concurrent_acceptances_for_same_student(concurrent_workflow):
    client, data, sessions = concurrent_workflow
    teams = [await create(client, data, student=index) for index in (0, 2)]
    invitations = [await invite(client, data, team, leader=leader, recipient=1) for team, leader in zip(teams, (0, 2))]
    responses = await compete(sessions, select(StudentProfile).where(StudentProfile.id == data["profiles"][1]), [lambda value=value: client.post(f"/api/v1/invitations/{value}/accept", headers=data["headers"][1]) for value in invitations])
    assert sorted(response.status_code for response in responses) == [200, 409]
    async with sessions() as session:
        statuses = list(await session.scalars(select(TeamMember.invitation_status).where(TeamMember.id.in_(invitations))))
        assert sorted(statuses) == sorted([InvitationStatus.ACCEPTED, InvitationStatus.INVITED])


@pytest.mark.asyncio
async def test_concurrent_acceptances_for_last_place(concurrent_workflow):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data, size=2)
    invitations = [await invite(client, data, team_id, recipient=index) for index in (1, 2)]
    responses = await compete(sessions, select(Team).where(Team.id == team_id), [lambda value=value, index=index: client.post(f"/api/v1/invitations/{value}/accept", headers=data["headers"][index]) for value, index in zip(invitations, (1, 2))])
    assert sorted(response.status_code for response in responses) == [200, 409]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(TeamMember).where(TeamMember.team_id == team_id, TeamMember.invitation_status == InvitationStatus.ACCEPTED)) == 2


@pytest.mark.asyncio
async def test_concurrent_team_creation_and_acceptance(concurrent_workflow):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data)
    invitation_id = await invite(client, data, team_id)
    responses = await compete(sessions, select(StudentProfile).where(StudentProfile.id == data["profiles"][1]), [
        lambda: client.post("/api/v1/teams", json={"name": "Competing"}, headers=data["headers"][1]),
        lambda: client.post(f"/api/v1/invitations/{invitation_id}/accept", headers=data["headers"][1]),
    ])
    assert sorted(response.status_code for response in responses) in ([200, 409], [201, 409])
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(TeamMember).where(TeamMember.profile_id == data["profiles"][1], TeamMember.invitation_status == InvitationStatus.ACCEPTED)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("same_topic", [False, True])
async def test_concurrent_approvals_respect_quota_and_topic(concurrent_workflow, same_topic):
    client, data, sessions = concurrent_workflow
    if same_topic:
        async with sessions() as session:
            (await session.get(SupervisorProfile, data["supervisors"][0])).max_teams = 2
            await session.commit()
    teams = [await create(client, data, student=index) for index in (0, 2)]
    applications = [await submit(client, data, team, leader=leader, topic=0 if same_topic else index) for index, (team, leader) in enumerate(zip(teams, (0, 2)))]
    responses = await compete(sessions, select(SupervisorProfile).where(SupervisorProfile.user_id == data["supervisors"][0]), [lambda value=value: client.post(f"/api/v1/applications/{value}/approve", json={}, headers=data["supervisor_headers"][0]) for value in applications])
    assert sorted(response.status_code for response in responses) == [200, 409]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Application).where(Application.status == ApplicationStatus.APPROVED)) == 1
        assert await session.scalar(select(func.count()).select_from(Application).where(Application.status == ApplicationStatus.PENDING)) == 1
        statuses = list(await session.scalars(select(Team.status).where(Team.id.in_(teams))))
        assert sorted(statuses) == sorted([TeamStatus.APPROVED, TeamStatus.LOCKED])


@pytest.mark.asyncio
async def test_duplicate_concurrent_approval(concurrent_workflow):
    client, data, sessions = concurrent_workflow
    application_id = await submit(client, data, await create(client, data))
    responses = await compete(sessions, select(SupervisorProfile).where(SupervisorProfile.user_id == data["supervisors"][0]), [lambda: client.post(f"/api/v1/applications/{application_id}/approve", json={}, headers=data["supervisor_headers"][0]) for _ in range(2)])
    assert sorted(response.status_code for response in responses) == [200, 409]


@pytest.mark.asyncio
async def test_submit_freezes_roster_before_waiting_acceptance(concurrent_workflow):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data)
    invitation_id = await invite(client, data, team_id)
    responses = await compete(sessions, select(Team).where(Team.id == team_id), [
        lambda: client.post(f"/api/v1/teams/{team_id}/applications", json={"topic_id": data["topics"][0], "justification": "Request"}, headers=data["headers"][0]),
        lambda: client.post(f"/api/v1/invitations/{invitation_id}/accept", headers=data["headers"][1]),
    ], ordered=True)
    assert [response.status_code for response in responses] == [201, 409]
    async with sessions() as session:
        assert (await session.get(TeamMember, invitation_id)).invitation_status == InvitationStatus.INVITED
        assert (await session.get(Team, team_id)).status == TeamStatus.LOCKED


@pytest.mark.asyncio
async def test_concurrent_submissions_only_one_pending(concurrent_workflow):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data)
    responses = await compete(sessions, select(Team).where(Team.id == team_id), [lambda topic=topic: client.post(f"/api/v1/teams/{team_id}/applications", json={"topic_id": data["topics"][topic], "justification": "Request"}, headers=data["headers"][0]) for topic in (0, 1)])
    assert sorted(response.status_code for response in responses) == [201, 409]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Application).where(Application.team_id == team_id, Application.status == ApplicationStatus.PENDING)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("approval_first", [True, False])
async def test_quota_reduction_serializes_with_approval(concurrent_workflow, approval_first):
    client, data, sessions = concurrent_workflow
    application_id = await submit(client, data, await create(client, data))
    approve = lambda: client.post(f"/api/v1/applications/{application_id}/approve", json={}, headers=data["supervisor_headers"][0])
    reduce = lambda: client.put(f"/api/v1/admin/supervisors/{data['supervisors'][0]}/quota", json={"max_teams": 0}, headers=data["admin_headers"])
    responses = await compete(sessions, select(SupervisorProfile).where(SupervisorProfile.user_id == data["supervisors"][0]), [approve, reduce] if approval_first else [reduce, approve], ordered=True)
    assert [response.status_code for response in responses] == [200, 409]
    async with sessions() as session:
        quota = await session.get(SupervisorProfile, data["supervisors"][0])
        approved = await session.scalar(select(func.count()).select_from(Application).where(Application.status == ApplicationStatus.APPROVED))
        assert approved <= quota.max_teams
        assert approved == (1 if approval_first else 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("assignment_first", [True, False])
async def test_program_assignment_serializes_with_acceptance(concurrent_workflow, assignment_first):
    client, data, sessions = concurrent_workflow
    async with sessions() as session:
        program_id = await study_program_id(session, "CS")
        await session.commit()
    team_id = await create(client, data)
    invitation_id = await invite(client, data, team_id)
    assign = lambda: client.put(f"/api/v1/admin/students/{data['students'][1]}/program", json={"program_id": program_id}, headers=data["admin_headers"])
    accept = lambda: client.post(f"/api/v1/invitations/{invitation_id}/accept", headers=data["headers"][1])
    responses = await compete(sessions, select(StudentProfile).where(StudentProfile.id == data["profiles"][1]), [assign, accept] if assignment_first else [accept, assign], ordered=True)
    assert [response.status_code for response in responses] == [200, 409]
    async with sessions() as session:
        profile = await session.get(StudentProfile, data["profiles"][1])
        invitation = await session.get(TeamMember, invitation_id)
        if assignment_first:
            assert profile.program_id == program_id and invitation.invitation_status == InvitationStatus.INVITED
        else:
            assert profile.program_id != program_id and invitation.invitation_status == InvitationStatus.ACCEPTED


@pytest.mark.asyncio
async def test_public_profile_edit_preserves_concurrent_quota_change(concurrent_workflow):
    client, data, sessions = concurrent_workflow
    async with sessions() as session:
        interest = Interest(name="Software Engineering")
        session.add(interest)
        await session.commit()
        interest_id = interest.id
    supervisor_id = data["supervisors"][0]
    responses = await compete(sessions, select(SupervisorProfile).where(SupervisorProfile.user_id == supervisor_id), [
        lambda: client.put("/api/v1/supervisors/me", json={"bio": "Updated research profile", "interest_ids": [interest_id]}, headers=data["supervisor_headers"][0]),
        lambda: client.put(f"/api/v1/admin/supervisors/{supervisor_id}/quota", json={"max_teams": 2}, headers=data["admin_headers"]),
    ])
    assert [response.status_code for response in responses] == [200, 200]
    async with sessions() as session:
        profile = await session.get(SupervisorProfile, supervisor_id)
        assert profile.max_teams == 2 and profile.bio == "Updated research profile"
        assert await session.scalar(select(SupervisorInterest.interest_id).where(SupervisorInterest.supervisor_id == supervisor_id)) == interest_id
