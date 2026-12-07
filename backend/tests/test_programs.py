import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models import Application, StudentProfile, Team, TeamMember, Topic
from app.models.enums import ApplicationStatus, InvitationStatus, TeamStatus, TopicStatus, UserRole
from tests.helpers import authorization
from tests.program_helpers import study_program_id
from tests.workflow_helpers import accept, create, invite, submit, workflow_cohort


@pytest_asyncio.fixture
async def program_data(session, actors):
    data = await workflow_cohort(session)
    data["admin_headers"] = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    data["program_ids"] = {code: await study_program_id(session, code) for code in ("SE", "CS", "IT")}
    await session.commit()
    return data


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, *UserRole])
async def test_program_access_matrix(client, actors, program_data, role):
    data = program_data
    headers = authorization(actors[role]) if role else {}
    listing = await client.get("/api/v1/programs", headers=headers)
    assert listing.status_code == (401 if role is None else 200)
    response = await client.post("/api/v1/programs", json={"code": "DS", "name": "Data Science"}, headers=headers)
    assert response.status_code == (401 if role is None else 201 if role == UserRole.DEPARTMENT_ADMIN else 403)
    response = await client.put(f"/api/v1/admin/students/{data['students'][0]}/program", json={"program_id": data["program_ids"]["SE"]}, headers=headers)
    assert response.status_code == (401 if role is None else 200 if role == UserRole.DEPARTMENT_ADMIN else 403)
    response = await client.put(f"/api/v1/programs/{data['program_ids']['CS']}", json={"code": "CS", "name": "Computer Science"}, headers=headers)
    assert response.status_code == (401 if role is None else 200 if role == UserRole.DEPARTMENT_ADMIN else 403)


@pytest.mark.asyncio
async def test_program_codes_normalize_and_remain_unique(client, program_data):
    headers = program_data["admin_headers"]
    response = await client.post("/api/v1/programs", json={"code": " ds ", "name": "Data Science"}, headers=headers)
    assert response.status_code == 201 and response.json()["code"] == "DS"
    assert (await client.post("/api/v1/programs", json={"code": "ds", "name": "Duplicate"}, headers=headers)).status_code == 409
    response = await client.put("/api/v1/programs/2147483647", json={"code": "X", "name": "Missing"}, headers=headers)
    assert response.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["", " ", "SE CS", "SE/IT", "A" * 21, "SE\x00"])
async def test_program_code_validation(client, program_data, code):
    response = await client.post("/api/v1/programs", json={"code": code, "name": "Invalid"}, headers=program_data["admin_headers"])
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_student_cannot_edit_confirmed_program(client, program_data):
    data = program_data
    payload = {"student_id": "FLOW-0", "primary_role": "FULLSTACK"}
    for extra in ({"program_id": data["program_ids"]["CS"]}, {"program": {"code": "CS"}}):
        assert (await client.put("/api/v1/profiles/me", json={**payload, **extra}, headers=data["headers"][0])).status_code == 422
    response = await client.put("/api/v1/profiles/me", json=payload, headers=data["headers"][0])
    assert response.status_code == 200 and response.json()["program"]["code"] == "SE"


@pytest.mark.asyncio
async def test_admin_assignment_and_unknown_program(client, program_data):
    data = program_data
    path = f"/api/v1/admin/students/{data['students'][1]}/program"
    response = await client.put(path, json={"program_id": data["program_ids"]["CS"]}, headers=data["admin_headers"])
    assert response.status_code == 200 and response.json()["program"]["code"] == "CS"
    assert (await client.put(path, json={"program_id": 2147483647}, headers=data["admin_headers"])).status_code == 404
    assert (await client.get("/api/v1/profiles/me", headers=data["headers"][1])).json()["program"]["code"] == "CS"


@pytest.mark.asyncio
async def test_unconfirmed_profile_can_edit_but_not_create_or_match(client, session, program_data):
    data = program_data
    (await session.get(StudentProfile, data["profiles"][0])).program_id = None
    await session.commit()
    assert (await client.get("/api/v1/profiles/me", headers=data["headers"][0])).json()["program"] is None
    assert (await client.post("/api/v1/teams", json={"name": "Unconfirmed"}, headers=data["headers"][0])).status_code == 409
    assert (await client.get("/api/v1/recommendations/teammates", headers=data["headers"][0])).status_code == 409
    response = await client.put(f"/api/v1/admin/students/{data['students'][0]}/program", json={"program_id": data["program_ids"]["SE"]}, headers=data["admin_headers"])
    assert response.status_code == 200
    assert await create(client, data)


@pytest.mark.asyncio
async def test_cross_program_invitation_and_acceptance_are_rejected(client, session, program_data):
    data = program_data
    team_id = await create(client, data)
    (await session.get(StudentProfile, data["profiles"][1])).program_id = data["program_ids"]["CS"]
    await session.commit()
    response = await client.post(f"/api/v1/teams/{team_id}/invitations", json={"user_id": data["students"][1]}, headers=data["headers"][0])
    assert response.status_code == 409
    legacy = TeamMember(team_id=team_id, profile_id=data["profiles"][1], role_in_team="FRONTEND")
    session.add(legacy)
    await session.commit()
    invitation_id = legacy.id
    response = await client.post(f"/api/v1/invitations/{invitation_id}/accept", headers=data["headers"][1])
    assert response.status_code == 409
    assert (await session.get(TeamMember, invitation_id)).invitation_status == InvitationStatus.INVITED


@pytest.mark.asyncio
async def test_program_change_after_invitation_is_rechecked(client, program_data):
    data = program_data
    invitation_id = await invite(client, data, await create(client, data))
    response = await client.put(f"/api/v1/admin/students/{data['students'][1]}/program", json={"program_id": data["program_ids"]["IT"]}, headers=data["admin_headers"])
    assert response.status_code == 200
    assert (await client.post(f"/api/v1/invitations/{invitation_id}/accept", headers=data["headers"][1])).status_code == 409
    assert (await client.post(f"/api/v1/invitations/{invitation_id}/decline", headers=data["headers"][1])).status_code == 200


@pytest.mark.asyncio
async def test_confirmed_team_program_is_immutable(client, program_data):
    data = program_data
    team_id = await create(client, data)
    await accept(client, data, await invite(client, data, team_id))
    for index in (0, 1):
        response = await client.put(f"/api/v1/admin/students/{data['students'][index]}/program", json={"program_id": data["program_ids"]["CS"]}, headers=data["admin_headers"])
        assert response.status_code == 409
    assert (await client.get("/api/v1/teams/me", headers=data["headers"][0])).json()["program"]["code"] == "SE"


@pytest.mark.asyncio
async def test_legacy_team_initial_program_confirmation(client, session, program_data):
    data = program_data
    team_id = await create(client, data)
    await accept(client, data, await invite(client, data, team_id))
    (await session.get(StudentProfile, data["profiles"][0])).program_id = None
    await session.commit()
    path = f"/api/v1/admin/students/{data['students'][0]}/program"
    assert (await client.put(path, json={"program_id": data["program_ids"]["CS"]}, headers=data["admin_headers"])).status_code == 409
    assert (await client.put(path, json={"program_id": data["program_ids"]["SE"]}, headers=data["admin_headers"])).status_code == 200


@pytest.mark.asyncio
async def test_teammate_recommendations_filter_programs(client, session, program_data):
    data = program_data
    for index, program in ((1, data["program_ids"]["CS"]), (2, None)):
        (await session.get(StudentProfile, data["profiles"][index])).program_id = program
    await session.commit()
    response = await client.get("/api/v1/recommendations/teammates", headers=data["headers"][0])
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 5
    assert all(item["profile"]["program"]["code"] == "SE" for item in items)
    assert not {data["students"][1], data["students"][2]} & {item["profile"]["user_id"] for item in items}


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [1, 2, 3])
async def test_one_to_three_student_team_can_be_approved(client, session, program_data, size):
    data = program_data
    team_id = await create(client, data, size=size)
    for index in range(1, size):
        await accept(client, data, await invite(client, data, team_id, recipient=index), index)
    (await session.get(Topic, data["topics"][0])).max_team_size = size
    await session.commit()
    application_id = await submit(client, data, team_id)
    response = await client.post(f"/api/v1/applications/{application_id}/approve", json={}, headers=data["supervisor_headers"][0])
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_fourth_student_is_not_accepted(client, program_data):
    data = program_data
    team_id = await create(client, data)
    for index in (1, 2):
        await accept(client, data, await invite(client, data, team_id, recipient=index), index)
    invitation_id = await invite(client, data, team_id, recipient=3)
    assert (await client.post(f"/api/v1/invitations/{invitation_id}/accept", headers=data["headers"][3])).status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("after_submission", [False, True])
async def test_mixed_roster_is_rejected_on_submit_and_approval(client, session, program_data, after_submission):
    data = program_data
    team_id = await create(client, data)
    await accept(client, data, await invite(client, data, team_id))
    application_id = await submit(client, data, team_id) if after_submission else None
    (await session.get(StudentProfile, data["profiles"][1])).program_id = data["program_ids"]["CS"]
    await session.commit()
    if after_submission:
        response = await client.post(f"/api/v1/applications/{application_id}/approve", json={}, headers=data["supervisor_headers"][0])
        assert response.status_code == 409
        assert (await session.get(Application, application_id)).status == ApplicationStatus.PENDING
        assert (await session.get(Team, team_id)).status == TeamStatus.LOCKED
        assert (await session.get(Topic, data["topics"][0])).status == TopicStatus.AVAILABLE
    else:
        response = await client.post(f"/api/v1/teams/{team_id}/applications", json={"topic_id": data["topics"][0], "justification": "Request"}, headers=data["headers"][0])
        assert response.status_code == 409
        assert await session.scalar(select(Application.id).where(Application.team_id == team_id)) is None
