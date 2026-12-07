import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.models import Application, SupervisorProfile, Team, TeamMember, Topic
from app.models.enums import ApplicationStatus, InvitationStatus, TeamStatus, TopicStatus, UserRole
from app.schemas.workflow import TeamWrite
from app.services.applications import decide_application
from app.services.teams import create_team
from tests.helpers import authorization
from tests.workflow_helpers import accept, create, invite, submit, workflow_cohort


@pytest_asyncio.fixture
async def workflow_data(session):
    return await workflow_cohort(session)


@pytest.mark.asyncio
async def test_complete_workflow(client, session, workflow_data):
    data = workflow_data
    team_id = await create(client, data)
    initial = (await client.get("/api/v1/teams/me", headers=data["headers"][0])).json()
    assert initial["leader_user_id"] == data["students"][0]
    assert len(initial["members"]) == 1 and initial["members"][0]["invitation_status"] == "ACCEPTED"
    invitation_id = await invite(client, data, team_id)
    inbox = (await client.get("/api/v1/invitations?status=INVITED", headers=data["headers"][1])).json()
    assert inbox["total"] == 1 and inbox["items"][0]["id"] == invitation_id
    invitation = await accept(client, data, invitation_id)
    assert invitation["role_in_team"] == "FRONTEND" and invitation["invitation_status"] == "ACCEPTED"
    application_id = await submit(client, data, team_id)
    team = (await client.get(f"/api/v1/teams/{team_id}", headers=data["headers"][1])).json()
    assert team["status"] == "LOCKED"
    for headers in [data["headers"][0], data["headers"][1], data["supervisor_headers"][0]]:
        listing = await client.get("/api/v1/applications?status=PENDING&limit=1", headers=headers)
        assert listing.json()["total"] == 1 and listing.json()["items"][0]["id"] == application_id
    response = await client.post(f"/api/v1/applications/{application_id}/approve", json={"feedback": "Approved scope"}, headers=data["supervisor_headers"][0])
    assert response.status_code == 200
    application = response.json()
    assert application["status"] == "APPROVED" and application["feedback"] == "Approved scope"
    assert application["decided_at"] >= application["submitted_at"]
    assert (await session.get(Team, team_id)).status == TeamStatus.APPROVED
    assert (await session.get(Topic, data["topics"][0])).status == TopicStatus.ALLOCATED
    assert (await client.get(f"/api/v1/applications/{application_id}", headers=data["headers"][1])).status_code == 200
    assert (await client.post(f"/api/v1/applications/{application_id}/approve", json={}, headers=data["supervisor_headers"][0])).status_code == 409


@pytest.mark.asyncio
async def test_decline_and_terminal_invitation(client, workflow_data):
    data = workflow_data
    team_id = await create(client, data)
    invitation_id = await invite(client, data, team_id)
    response = await client.post(f"/api/v1/invitations/{invitation_id}/decline", headers=data["headers"][1])
    assert response.status_code == 200 and response.json()["invitation_status"] == "DECLINED"
    for action in ("accept", "decline"):
        assert (await client.post(f"/api/v1/invitations/{invitation_id}/{action}", headers=data["headers"][1])).status_code == 409
    assert (await client.post(f"/api/v1/teams/{team_id}/invitations", json={"user_id": data["students"][1]}, headers=data["headers"][0])).status_code == 409
    assert await create(client, data, student=1)


@pytest.mark.asyncio
async def test_team_and_invitation_ownership(client, workflow_data):
    data = workflow_data
    team_id = await create(client, data)
    invitation_id = await invite(client, data, team_id)
    headers = data["headers"][2]
    assert (await client.get(f"/api/v1/teams/{team_id}", headers=headers)).status_code == 403
    assert (await client.put(f"/api/v1/teams/{team_id}", json={"name": "Other", "max_team_size": 2}, headers=headers)).status_code == 403
    assert (await client.post(f"/api/v1/teams/{team_id}/invitations", json={"user_id": data["students"][3]}, headers=headers)).status_code == 403
    for action in ("accept", "decline"):
        assert (await client.post(f"/api/v1/invitations/{invitation_id}/{action}", headers=headers)).status_code == 403
    assert (await client.post(f"/api/v1/teams/{team_id}/applications", json={"topic_id": data["topics"][0], "justification": "Request"}, headers=headers)).status_code == 403
    assert (await client.get("/api/v1/invitations", headers=headers)).json()["total"] == 0


@pytest.mark.asyncio
async def test_single_membership_and_last_place(client, workflow_data):
    data = workflow_data
    team_id = await create(client, data, size=2)
    first = await invite(client, data, team_id)
    second = await invite(client, data, team_id, recipient=2)
    other_team = await create(client, data, student=3)
    competing = await invite(client, data, other_team, leader=3, recipient=1)
    await accept(client, data, first)
    for invitation_id, recipient in [(first, 1), (second, 2), (competing, 1)]:
        assert (await client.post(f"/api/v1/invitations/{invitation_id}/accept", headers=data["headers"][recipient])).status_code == 409
    assert (await client.post("/api/v1/teams", json={"name": "Another"}, headers=data["headers"][1])).status_code == 409
    assert (await client.post(f"/api/v1/teams/{other_team}/invitations", json={"user_id": data["students"][0]}, headers=data["headers"][3])).status_code == 409
    inbox = (await client.get("/api/v1/invitations?status=INVITED", headers=data["headers"][2])).json()
    assert inbox["items"][0]["id"] == second


@pytest.mark.asyncio
async def test_locked_roster_and_rejection_reopens_team(client, session, workflow_data):
    data = workflow_data
    team_id = await create(client, data)
    pending_invitation = await invite(client, data, team_id)
    application_id = await submit(client, data, team_id)
    assert (await client.post(f"/api/v1/invitations/{pending_invitation}/accept", headers=data["headers"][1])).status_code == 409
    assert (await client.put(f"/api/v1/teams/{team_id}", json={"name": "Changed"}, headers=data["headers"][0])).status_code == 409
    assert (await client.post(f"/api/v1/teams/{team_id}/invitations", json={"user_id": data["students"][2]}, headers=data["headers"][0])).status_code == 409
    assert (await client.post(f"/api/v1/teams/{team_id}/applications", json={"topic_id": data["topics"][1], "justification": "Duplicate"}, headers=data["headers"][0])).status_code == 409
    response = await client.post(f"/api/v1/applications/{application_id}/reject", json={"feedback": "Refine scope"}, headers=data["supervisor_headers"][0])
    assert response.status_code == 200 and response.json()["status"] == "REJECTED"
    assert (await session.get(Team, team_id)).status == TeamStatus.FORMING
    assert (await session.get(Topic, data["topics"][0])).status == TopicStatus.AVAILABLE
    await accept(client, data, pending_invitation)
    second_application = await submit(client, data, team_id)
    assert second_application != application_id
    assert await session.scalar(select(func.count()).select_from(Application).where(Application.team_id == team_id)) == 2


@pytest.mark.asyncio
async def test_supervisor_scope_and_quota_conflict_preserves_pending(client, session, workflow_data):
    data = workflow_data
    team_id = await create(client, data)
    application_id = await submit(client, data, team_id)
    for action in ("approve", "reject"):
        response = await client.post(f"/api/v1/applications/{application_id}/{action}", json={"feedback": "Decision"}, headers=data["supervisor_headers"][1])
        assert response.status_code == 403
    assert (await client.get(f"/api/v1/applications/{application_id}", headers=data["supervisor_headers"][1])).status_code == 403
    assert (await client.get(f"/api/v1/applications/{application_id}", headers=data["headers"][2])).status_code == 403
    assert (await client.get("/api/v1/applications", headers=data["supervisor_headers"][1])).json()["total"] == 0
    quota = await session.get(SupervisorProfile, data["supervisors"][0])
    quota.max_teams = 0
    await session.commit()
    response = await client.post(f"/api/v1/applications/{application_id}/approve", json={}, headers=data["supervisor_headers"][0])
    assert response.status_code == 409
    assert (await session.get(Application, application_id)).status == ApplicationStatus.PENDING
    assert (await session.get(Team, team_id)).status == TeamStatus.LOCKED
    assert (await session.get(Topic, data["topics"][0])).status == TopicStatus.AVAILABLE


@pytest.mark.asyncio
async def test_archived_topic_rejects_submission_and_approval_but_allows_rejection(client, session, workflow_data):
    data = workflow_data
    team_id = await create(client, data)
    application_id = await submit(client, data, team_id)
    (await session.get(Topic, data["topics"][0])).status = TopicStatus.ARCHIVED
    await session.commit()
    assert (await client.post(f"/api/v1/applications/{application_id}/approve", json={}, headers=data["supervisor_headers"][0])).status_code == 409
    assert (await client.post(f"/api/v1/applications/{application_id}/reject", json={"feedback": "Topic archived"}, headers=data["supervisor_headers"][0])).status_code == 200
    response = await client.post(f"/api/v1/teams/{team_id}/applications", json={"topic_id": data["topics"][0], "justification": "Request"}, headers=data["headers"][0])
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_roster_capacity_rechecked_on_submit_and_approval(client, session, workflow_data):
    data = workflow_data
    team_id = await create(client, data)
    for recipient in (1, 2):
        await accept(client, data, await invite(client, data, team_id, recipient=recipient), recipient)
    assert (await client.put(f"/api/v1/teams/{team_id}", json={"name": "Smaller", "max_team_size": 2}, headers=data["headers"][0])).status_code == 409
    topic = await session.get(Topic, data["topics"][0])
    topic.max_team_size = 2
    await session.commit()
    assert (await client.post(f"/api/v1/teams/{team_id}/applications", json={"topic_id": topic.id, "justification": "Request"}, headers=data["headers"][0])).status_code == 409
    topic = await session.get(Topic, data["topics"][0])
    topic.max_team_size = 3
    await session.commit()
    application_id = await submit(client, data, team_id)
    (await session.get(Topic, data["topics"][0])).max_team_size = 2
    await session.commit()
    assert (await client.post(f"/api/v1/applications/{application_id}/approve", json={}, headers=data["supervisor_headers"][0])).status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [{}, {"feedback": ""}, {"feedback": "   "}, {"feedback": "No", "status": "APPROVED"}])
async def test_rejection_requires_feedback(client, workflow_data, body):
    data = workflow_data
    application_id = await submit(client, data, await create(client, data))
    assert (await client.post(f"/api/v1/applications/{application_id}/reject", json=body, headers=data["supervisor_headers"][0])).status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [{"name": " "}, {"name": "Team", "max_team_size": 0}, {"name": "Team", "max_team_size": 4}, {"name": "Team", "max_team_size": True}, {"name": "Team", "leader_id": 1}])
async def test_team_validation(client, workflow_data, body):
    assert (await client.post("/api/v1/teams", json=body, headers=workflow_data["headers"][0])).status_code == 422


@pytest.mark.asyncio
async def test_missing_resources_and_profile(client, actors, workflow_data):
    headers = workflow_data["headers"][0]
    no_profile_headers = authorization(actors[UserRole.STUDENT])
    for path in ("/teams/me", "/teams/2147483647", "/applications/2147483647"):
        assert (await client.get("/api/v1" + path, headers=headers)).status_code == 404
    for path in ("/invitations/2147483647/accept", "/invitations/2147483647/decline"):
        assert (await client.post("/api/v1" + path, headers=headers)).status_code == 404
    assert (await client.post("/api/v1/teams", json={"name": "No profile"}, headers=no_profile_headers)).status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, UserRole.DEPARTMENT_ADMIN])
@pytest.mark.parametrize("method,path,body", [
    ("POST", "/teams", {"name": "Team"}), ("GET", "/teams/me", None), ("GET", "/teams/1", None),
    ("PUT", "/teams/1", {"name": "Team"}), ("POST", "/teams/1/invitations", {"user_id": 1}),
    ("GET", "/invitations", None), ("POST", "/invitations/1/accept", None), ("POST", "/invitations/1/decline", None),
    ("POST", "/teams/1/applications", {"topic_id": 1, "justification": "Request"}),
    ("GET", "/applications", None), ("GET", "/applications/1", None),
    ("POST", "/applications/1/approve", {}), ("POST", "/applications/1/reject", {"feedback": "No"}),
])
async def test_workflow_authentication_and_admin_isolation(client, actors, role, method, path, body):
    response = await client.request(method, "/api/v1" + path, json=body, headers=authorization(actors[role]) if role else {})
    assert response.status_code == (401 if role is None else 403)


@pytest.mark.asyncio
async def test_database_failure_rolls_back_partial_team(session, workflow_data, monkeypatch):
    original = session.flush

    async def fail_after_flush(*args, **kwargs):
        await original(*args, **kwargs)
        raise OperationalError("test failure", {}, Exception("connection failure"))

    monkeypatch.setattr(session, "flush", fail_after_flush)
    with pytest.raises(HTTPException) as error:
        await create_team(session, workflow_data["students"][0], TeamWrite(name="Partial"))
    assert error.value.status_code == 503
    monkeypatch.undo()
    assert await session.scalar(select(func.count()).select_from(Team)) == 0
    assert await session.scalar(select(func.count()).select_from(TeamMember)) == 0


@pytest.mark.asyncio
async def test_database_failure_rolls_back_all_allocation_states(client, session, workflow_data, monkeypatch):
    data = workflow_data
    team_id = await create(client, data)
    application_id = await submit(client, data, team_id)
    original = session.flush

    async def fail_after_flush(*args, **kwargs):
        await original(*args, **kwargs)
        raise OperationalError("test failure", {}, Exception("connection failure"))

    monkeypatch.setattr(session, "flush", fail_after_flush)
    with pytest.raises(HTTPException) as error:
        await decide_application(session, data["supervisors"][0], application_id, True, None)
    assert error.value.status_code == 503
    monkeypatch.undo()
    assert (await session.get(Application, application_id)).status == ApplicationStatus.PENDING
    assert (await session.get(Team, team_id)).status == TeamStatus.LOCKED
    assert (await session.get(Topic, data["topics"][0])).status == TopicStatus.AVAILABLE


@pytest.mark.asyncio
async def test_student_and_supervisor_role_boundaries(client, workflow_data):
    data = workflow_data
    for method, path, body in [
        ("POST", "/teams", {"name": "Invalid"}), ("GET", "/teams/me", None), ("GET", "/teams/1", None),
        ("PUT", "/teams/1", {"name": "Invalid"}), ("POST", "/teams/1/invitations", {"user_id": 1}),
        ("GET", "/invitations", None), ("POST", "/invitations/1/accept", None), ("POST", "/invitations/1/decline", None),
        ("POST", "/teams/1/applications", {"topic_id": 1, "justification": "Request"}),
    ]:
        response = await client.request(method, "/api/v1" + path, json=body, headers=data["supervisor_headers"][0])
        assert response.status_code == 403
    for action in ("approve", "reject"):
        response = await client.post(f"/api/v1/applications/1/{action}", json={"feedback": "Not permitted"}, headers=data["headers"][0])
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_forming_team_edit_and_nonleader_application(client, workflow_data):
    data = workflow_data
    team_id = await create(client, data)
    await accept(client, data, await invite(client, data, team_id))
    response = await client.put(f"/api/v1/teams/{team_id}", json={"name": "Renamed", "max_team_size": 2}, headers=data["headers"][0])
    assert response.status_code == 200 and response.json()["name"] == "Renamed" and response.json()["max_team_size"] == 2
    response = await client.post(f"/api/v1/teams/{team_id}/applications", json={"topic_id": data["topics"][0], "justification": "Request"}, headers=data["headers"][1])
    assert response.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["invitations", "applications"])
@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "status=UNKNOWN"])
async def test_workflow_listing_validation(client, workflow_data, endpoint, query):
    assert (await client.get(f"/api/v1/{endpoint}?{query}", headers=workflow_data["headers"][0])).status_code == 422
