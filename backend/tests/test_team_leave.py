import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.models import Application, StudentProfile, Team, TeamMember
from app.models.enums import InvitationStatus, TeamStatus, UserRole
from tests.helpers import authorization
from tests.workflow_helpers import accept, create, invite, submit, workflow_cohort
from tests.test_workflow_concurrency import compete, concurrent_workflow


async def leave(client, data, team_id, student=1):
    return await client.post(
        f"/api/v1/teams/{team_id}/leave", headers=data["headers"][student]
    )


@pytest_asyncio.fixture
async def leave_data(client, session, actors):
    data = await workflow_cohort(session)
    data["team_id"] = await create(client, data, size=2)
    data["membership_id"] = await invite(client, data, data["team_id"])
    await accept(client, data, data["membership_id"])
    await invite(client, data, data["team_id"], recipient=2)
    declined = await invite(client, data, data["team_id"], recipient=3)
    await client.post(
        f"/api/v1/invitations/{declined}/decline", headers=data["headers"][3]
    )
    data["actors"] = actors
    return data


@pytest.mark.asyncio
async def test_leave_frees_place_keeps_history_and_allows_new_team(
    client, session, leave_data
):
    data = leave_data
    response = await leave(client, data, data["team_id"])
    assert (
        response.status_code == 200 and response.json()["invitation_status"] == "LEFT"
    )
    assert response.json()["id"] == data["membership_id"]
    member = await session.get(TeamMember, data["membership_id"])
    assert member.invitation_status == InvitationStatus.LEFT
    assert (
        await client.get("/api/v1/teams/me", headers=data["headers"][1])
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/teams/{data['team_id']}", headers=data["headers"][1])
    ).status_code == 403
    history = await client.get(
        "/api/v1/invitations?status=LEFT", headers=data["headers"][1]
    )
    assert history.json()["items"][0]["id"] == data["membership_id"]
    assert (await leave(client, data, data["team_id"])).status_code == 409
    invitation_id = await session.scalar(
        select(TeamMember.id).where(
            TeamMember.team_id == data["team_id"],
            TeamMember.profile_id == data["profiles"][2],
        )
    )
    await accept(client, data, invitation_id, recipient=2)
    new_team = await create(client, data, student=1)
    assert new_team != data["team_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "actor",
    ["anonymous", "supervisor", "admin", "leader", "outsider", "invited", "declined"],
)
async def test_leave_access(client, leave_data, actor):
    data = leave_data
    headers = {
        "anonymous": {},
        "supervisor": authorization(data["actors"][UserRole.SUPERVISOR]),
        "admin": authorization(data["actors"][UserRole.DEPARTMENT_ADMIN]),
        "leader": data["headers"][0],
        "outsider": data["headers"][4],
        "invited": data["headers"][2],
        "declined": data["headers"][3],
    }[actor]
    response = await client.post(
        f"/api/v1/teams/{data['team_id']}/leave", headers=headers
    )
    assert response.status_code == (401 if actor == "anonymous" else 403)


@pytest.mark.asyncio
@pytest.mark.parametrize("state", [TeamStatus.LOCKED, TeamStatus.APPROVED])
async def test_leave_rejects_locked_rosters(client, session, leave_data, state):
    data = leave_data
    (await session.get(Team, data["team_id"])).status = state
    await session.commit()
    assert (await leave(client, data, data["team_id"])).status_code == 409


@pytest.mark.asyncio
async def test_active_application_blocks_leave_even_if_team_state_is_inconsistent(
    client, session, leave_data
):
    data = leave_data
    await submit(client, data, data["team_id"])
    (await session.get(Team, data["team_id"])).status = TeamStatus.FORMING
    await session.commit()
    assert (await leave(client, data, data["team_id"])).status_code == 409


@pytest.mark.asyncio
async def test_leave_after_rejection_preserves_snapshot_and_updates_recommendations(
    client, leave_data
):
    data = leave_data
    app_id = await submit(client, data, data["team_id"])
    path = f"/api/v1/applications/{app_id}"
    owner = data["supervisor_headers"][0]
    snapshot = (await client.get(path + "/snapshot", headers=owner)).json()
    assert (
        await client.post(
            path + "/reject", headers=owner, json={"feedback": "Revise roster"}
        )
    ).status_code == 200
    assert (await leave(client, data, data["team_id"])).status_code == 200
    assert (await client.get(path + "/snapshot", headers=owner)).json() == snapshot
    assert (
        await client.get(path + "/snapshot", headers=data["headers"][1])
    ).status_code == 403
    topics = await client.get(
        f"/api/v1/recommendations/teams/{data['team_id']}/topics",
        headers=data["headers"][0],
    )
    assert topics.json()["member_user_ids"] == data["students"][:1]
    assert (
        await client.get(
            f"/api/v1/recommendations/teams/{data['team_id']}/topics",
            headers=data["headers"][1],
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_leave_failure_rolls_back_membership(
    client, session, leave_data, monkeypatch
):
    data = leave_data
    original = session.flush

    async def fail_flush(*args, **kwargs):
        await original(*args, **kwargs)
        raise OperationalError("leave", {}, Exception("simulated failure"))

    monkeypatch.setattr(session, "flush", fail_flush)
    assert (await leave(client, data, data["team_id"])).status_code == 503
    member = await session.get(TeamMember, data["membership_id"])
    assert member.invitation_status == InvitationStatus.ACCEPTED


@pytest.mark.asyncio
async def test_leave_resource_validation(client, leave_data):
    data = leave_data
    assert (await leave(client, data, 2147483647)).status_code == 404
    assert (await leave(client, data, 0)).status_code == 422


@pytest.mark.asyncio
async def test_duplicate_concurrent_leave(concurrent_workflow):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data)
    await accept(client, data, await invite(client, data, team_id))
    responses = await compete(
        sessions,
        select(StudentProfile).where(StudentProfile.id == data["profiles"][1]),
        [lambda: leave(client, data, team_id) for _ in range(2)],
    )
    assert sorted(response.status_code for response in responses) == [200, 409]
    async with sessions() as session:
        assert (
            await session.scalar(
                select(func.count())
                .select_from(TeamMember)
                .where(
                    TeamMember.team_id == team_id,
                    TeamMember.invitation_status == InvitationStatus.ACCEPTED,
                )
            )
            == 1
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("leave_first", [True, False])
async def test_leave_serializes_with_submission(concurrent_workflow, leave_first):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data)
    await accept(client, data, await invite(client, data, team_id))
    requests = [
        lambda: leave(client, data, team_id),
        lambda: client.post(
            f"/api/v1/teams/{team_id}/applications",
            headers=data["headers"][0],
            json={"topic_id": data["topics"][0], "justification": "Ready"},
        ),
    ]
    if not leave_first:
        requests.reverse()
    responses = await compete(
        sessions, select(Team).where(Team.id == team_id), requests, ordered=True
    )
    assert [response.status_code for response in responses] == (
        [200, 201] if leave_first else [201, 409]
    )
    async with sessions() as session:
        application = await session.scalar(
            select(Application).where(Application.team_id == team_id)
        )
        assert len(application.submission_snapshot["team"]["members"]) == (
            1 if leave_first else 2
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("leave_first", [True, False])
async def test_leave_serializes_with_joining_other_team(
    concurrent_workflow, leave_first
):
    client, data, sessions = concurrent_workflow
    first = await create(client, data)
    second = await create(client, data, student=2)
    first_invite = await invite(client, data, first)
    other_invite = await invite(client, data, second, leader=2)
    await accept(client, data, first_invite)
    requests = [
        lambda: leave(client, data, first),
        lambda: client.post(
            f"/api/v1/invitations/{other_invite}/accept", headers=data["headers"][1]
        ),
    ]
    if not leave_first:
        requests.reverse()
    responses = await compete(
        sessions,
        select(StudentProfile).where(StudentProfile.id == data["profiles"][1]),
        requests,
        ordered=True,
    )
    assert [response.status_code for response in responses] == (
        [200, 200] if leave_first else [409, 200]
    )
    async with sessions() as session:
        memberships = list(
            await session.scalars(
                select(TeamMember.team_id).where(
                    TeamMember.profile_id == data["profiles"][1],
                    TeamMember.invitation_status == InvitationStatus.ACCEPTED,
                )
            )
        )
        assert memberships == ([second] if leave_first else [])
