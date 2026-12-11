import pytest
import pytest_asyncio
from sqlalchemy import event, func, select

from app.models import Application, StudentInterest, StudentProfile, StudentSkill, SupervisorProfile, Team, TeamMember, Topic
from app.models.enums import ApplicationStatus, TeamStatus, TopicStatus, UserRole
from tests.helpers import authorization
from tests.workflow_helpers import accept, create, invite, submit, workflow_cohort


@pytest_asyncio.fixture
async def review_data(client, session, actors, catalog_items):
    data = await workflow_cohort(session)
    for index, level in ((0, 4), (1, 5)):
        profile = await session.get(StudentProfile, data["profiles"][index])
        profile.bio = f"Research profile {index}"
        profile.gpa = 3.5 + index / 10
        profile.preferred_methodologies = "Agile"
        session.add(StudentSkill(profile_id=profile.id, skill_id=catalog_items["skills"][index], proficiency_level=level))
        session.add(StudentInterest(profile_id=profile.id, interest_id=catalog_items["interests"][index]))
    await session.commit()
    team_id = await create(client, data)
    await accept(client, data, await invite(client, data, team_id))
    pending_invitation = await invite(client, data, team_id, recipient=2)
    declined_invitation = await invite(client, data, team_id, recipient=3)
    assert (await client.post(f"/api/v1/invitations/{declined_invitation}/decline", headers=data["headers"][3])).status_code == 200
    application_id = await submit(client, data, team_id)
    other_team = await create(client, data, student=4)
    other_application = await submit(client, data, other_team, leader=4, topic=3)
    data.update(team_id=team_id, application_id=application_id, pending_invitation=pending_invitation, other_team=other_team, other_application=other_application)
    data["admin_headers"] = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    data["foreign_supervisor_headers"] = authorization(actors[UserRole.SUPERVISOR])
    return data


@pytest.mark.asyncio
async def test_owner_reviews_only_accepted_members_and_public_profiles(client, review_data):
    data = review_data
    response = await client.get(f"/api/v1/applications/{data['application_id']}/team", headers=data["supervisor_headers"][0])
    assert response.status_code == 200
    body = response.json()
    assert body["application_id"] == data["application_id"] and body["team_id"] == data["team_id"]
    assert body["team_name"] == "Team 0" and body["status"] == "LOCKED" and body["max_team_size"] == 3
    assert body["roster_source"] == "current" and body["leader_user_id"] == data["students"][0]
    members = body["members"]
    assert [member["profile"]["user_id"] for member in members] == data["students"][:2]
    assert [member["is_leader"] for member in members] == [True, False]
    assert [member["role_in_team"] for member in members] == ["BACKEND", "FRONTEND"]
    for index, member in enumerate(members):
        profile = member["profile"]
        expected = await client.get(f"/api/v1/profiles/{data['students'][index]}", headers=data["supervisor_headers"][0])
        assert profile == expected.json()
        assert profile["primary_role"] == "BACKEND"
        assert profile["bio"] == f"Research profile {index}" and profile["preferred_methodologies"] == "Agile"
        assert profile["program"]["code"] == "SE"
        assert profile["skills"][0]["proficiency"] == 4 + index and len(profile["interests"]) == 1
        assert not {"email", "gpa", "student_id", "hashed_password", "profile_id"} & profile.keys()


@pytest.mark.asyncio
@pytest.mark.parametrize("actor", ["anonymous", "leader", "member", "invited", "admin", "foreign_supervisor", "other_supervisor"])
async def test_review_role_and_topic_ownership(client, review_data, actor):
    data = review_data
    headers = {"anonymous": {}, "leader": data["headers"][0], "member": data["headers"][1], "invited": data["headers"][2], "admin": data["admin_headers"], "foreign_supervisor": data["foreign_supervisor_headers"], "other_supervisor": data["supervisor_headers"][1]}[actor]
    response = await client.get(f"/api/v1/applications/{data['application_id']}/team", headers=headers)
    assert response.status_code == (401 if actor == "anonymous" else 403)
    assert set(response.json()) == {"detail"}


@pytest.mark.asyncio
async def test_supervisors_cannot_exchange_application_or_team_ids(client, review_data):
    data = review_data
    for index, application_id in ((0, data["other_application"]), (1, data["application_id"])):
        response = await client.get(f"/api/v1/applications/{application_id}/team", headers=data["supervisor_headers"][index])
        assert response.status_code == 403 and "members" not in response.json()
    response = await client.get(f"/api/v1/applications/{data['application_id']}/team?team_id={data['other_team']}", headers=data["supervisor_headers"][0])
    assert response.status_code == 200 and response.json()["team_id"] == data["team_id"]
    assert (await client.get(f"/api/v1/teams/{data['team_id']}", headers=data["supervisor_headers"][0])).status_code == 403
    assert (await client.get(f"/api/v1/applications/{data['application_id']}", headers=data["headers"][0])).status_code == 200


@pytest.mark.asyncio
async def test_nonexistent_application_returns_404(client, review_data):
    response = await client.get("/api/v1/applications/2147483647/team", headers=review_data["supervisor_headers"][0])
    assert response.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("application_id", ["0", "-1", "2147483648", "invalid"])
async def test_review_application_id_validation(client, review_data, application_id):
    response = await client.get(f"/api/v1/applications/{application_id}/team", headers=review_data["supervisor_headers"][0])
    assert response.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("decision", ["pending", "approve", "reject"])
async def test_owner_can_review_each_application_state(client, review_data, decision):
    data = review_data
    headers = data["supervisor_headers"][0]
    if decision != "pending":
        response = await client.post(f"/api/v1/applications/{data['application_id']}/{decision}", json={"feedback": "Scope reviewed"}, headers=headers)
        assert response.status_code == 200
    response = await client.get(f"/api/v1/applications/{data['application_id']}/team", headers=headers)
    assert response.status_code == 200 and len(response.json()["members"]) == 2
    assert response.json()["status"] == {"pending": "LOCKED", "approve": "APPROVED", "reject": "FORMING"}[decision]


@pytest.mark.asyncio
async def test_rejected_application_explicitly_returns_current_roster(client, review_data):
    data = review_data
    response = await client.post(f"/api/v1/applications/{data['application_id']}/reject", json={"feedback": "Add another specialist"}, headers=data["supervisor_headers"][0])
    assert response.status_code == 200
    await accept(client, data, data["pending_invitation"], recipient=2)
    response = await client.get(f"/api/v1/applications/{data['application_id']}/team", headers=data["supervisor_headers"][0])
    assert response.status_code == 200 and response.json()["roster_source"] == "current"
    assert [member["profile"]["user_id"] for member in response.json()["members"]] == data["students"][:3]


@pytest.mark.asyncio
async def test_review_does_not_change_workflow_or_quota(client, session, review_data):
    data = review_data
    before = await session.scalar(select(func.count()).select_from(TeamMember))
    for _ in range(2):
        assert (await client.get(f"/api/v1/applications/{data['application_id']}/team", headers=data["supervisor_headers"][0])).status_code == 200
    assert (await session.get(Application, data["application_id"])).status == ApplicationStatus.PENDING
    assert (await session.get(Team, data["team_id"])).status == TeamStatus.LOCKED
    assert (await session.get(Topic, data["topics"][0])).status == TopicStatus.AVAILABLE
    assert (await session.get(SupervisorProfile, data["supervisors"][0])).max_teams == 1
    assert await session.scalar(select(func.count()).select_from(TeamMember)) == before


@pytest.mark.asyncio
async def test_review_batches_profile_data_for_one_and_three_members(client, session, review_data):
    data = review_data
    team_id = await create(client, data, student=5)
    for index in (6, 7):
        await accept(client, data, await invite(client, data, team_id, leader=5, recipient=index), recipient=index)
    application_id = await submit(client, data, team_id, leader=5, topic=1)
    connection = await session.connection()
    statements, counts = [], []

    def count_selects(connection, cursor, statement, *args):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(connection.sync_connection, "after_cursor_execute", count_selects)
    try:
        for value, owner, size in ((data["other_application"], 1, 1), (application_id, 0, 3)):
            statements.clear()
            response = await client.get(f"/api/v1/applications/{value}/team", headers=data["supervisor_headers"][owner])
            assert response.status_code == 200 and len(response.json()["members"]) == size
            counts.append(len(statements))
    finally:
        event.remove(connection.sync_connection, "after_cursor_execute", count_selects)
    assert max(counts) <= 8
    assert counts[0] == counts[1]
