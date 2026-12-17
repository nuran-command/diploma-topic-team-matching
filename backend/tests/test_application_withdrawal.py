import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.models import Application, SupervisorProfile, Team, TeamMember, Topic
from app.models.enums import (
    ApplicationStatus,
    InvitationStatus,
    TeamStatus,
    TopicStatus,
    UserRole,
)
from tests.helpers import authorization
from tests.test_workflow_concurrency import compete, concurrent_workflow
from tests.workflow_helpers import accept, create, invite, submit, workflow_cohort


async def withdraw(client, data, application_id, student=0):
    return await client.post(
        f"/api/v1/applications/{application_id}/withdraw",
        headers=data["headers"][student],
    )


@pytest_asyncio.fixture
async def withdrawal_data(client, session, actors):
    data = await workflow_cohort(session)
    data["team_id"] = await create(client, data)
    await accept(client, data, await invite(client, data, data["team_id"]))
    data["invitation_id"] = await invite(client, data, data["team_id"], recipient=2)
    data["application_id"] = await submit(client, data, data["team_id"])
    data["admin_headers"] = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    return data


@pytest.mark.asyncio
async def test_withdraw_preserves_history_and_quota_and_allows_roster_changes_and_resubmission(
    client, session, withdrawal_data
):
    data = withdrawal_data
    path = f"/api/v1/applications/{data['application_id']}"
    leader = data["headers"][0]
    supervisor = data["supervisor_headers"][0]
    snapshot = (await client.get(path + "/snapshot", headers=leader)).json()
    quota_path = f"/api/v1/admin/supervisors/{data['supervisors'][0]}/quota"
    quota = (await client.get(quota_path, headers=data["admin_headers"])).json()
    response = await withdraw(client, data, data["application_id"])
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "WITHDRAWN" and result["feedback"] is None
    assert result["decided_at"] >= result["submitted_at"]
    assert (await session.get(Team, data["team_id"])).status == TeamStatus.FORMING
    assert (await session.get(Topic, data["topics"][0])).status == TopicStatus.AVAILABLE
    assert (await client.get(quota_path, headers=data["admin_headers"])).json() == {
        **quota,
        "pending_applications": 0,
    }
    for headers in [leader, data["headers"][1], supervisor]:
        history = await client.get(
            "/api/v1/applications?status=WITHDRAWN", headers=headers
        )
        assert history.status_code == 200 and history.json()["total"] == 1
        assert history.json()["items"][0]["id"] == data["application_id"]
        assert (
            await client.get(path + "/snapshot", headers=headers)
        ).json() == snapshot
        assert (
            await client.get("/api/v1/applications?status=PENDING", headers=headers)
        ).json()["total"] == 0
    for action, body in [("approve", {}), ("reject", {"feedback": "Too late"})]:
        assert (
            await client.post(path + "/" + action, json=body, headers=supervisor)
        ).status_code == 409
    await accept(client, data, data["invitation_id"], recipient=2)
    assert (
        await client.post(
            f"/api/v1/teams/{data['team_id']}/leave", headers=data["headers"][1]
        )
    ).status_code == 200
    assert (
        await client.put(
            f"/api/v1/teams/{data['team_id']}",
            json={"name": "Revised team"},
            headers=leader,
        )
    ).status_code == 200
    new_id = await submit(client, data, data["team_id"])
    assert new_id != data["application_id"]
    assert (await withdraw(client, data, data["application_id"])).status_code == 409
    assert (await session.get(Team, data["team_id"])).status == TeamStatus.LOCKED
    assert (await client.get(path + "/snapshot", headers=supervisor)).json() == snapshot
    assert (
        await session.scalar(
            select(func.count())
            .select_from(Application)
            .where(Application.team_id == data["team_id"])
        )
        == 2
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "actor",
    [
        "anonymous",
        "admin",
        "owner",
        "other_supervisor",
        "member",
        "outsider",
        "invitee",
    ],
)
async def test_withdraw_access(client, withdrawal_data, actor):
    data = withdrawal_data
    headers = {
        "anonymous": {},
        "admin": data["admin_headers"],
        "owner": data["supervisor_headers"][0],
        "other_supervisor": data["supervisor_headers"][1],
        "member": data["headers"][1],
        "outsider": data["headers"][3],
        "invitee": data["headers"][2],
    }[actor]
    response = await client.post(
        f"/api/v1/applications/{data['application_id']}/withdraw", headers=headers
    )
    assert response.status_code == (401 if actor == "anonymous" else 403)


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["approve", "reject", "withdraw"])
async def test_only_pending_application_can_be_withdrawn(
    client, session, withdrawal_data, action
):
    data = withdrawal_data
    path = f"/api/v1/applications/{data['application_id']}"
    if action == "withdraw":
        response = await withdraw(client, data, data["application_id"])
    else:
        response = await client.post(
            path + "/" + action,
            headers=data["supervisor_headers"][0],
            json={"feedback": "Decision"},
        )
    assert response.status_code == 200
    original = response.json()
    state = (await session.get(Team, data["team_id"])).status
    assert (await withdraw(client, data, data["application_id"])).status_code == 409
    assert (await client.get(path, headers=data["headers"][0])).json() == original
    assert (await session.get(Team, data["team_id"])).status == state


@pytest.mark.asyncio
@pytest.mark.parametrize("state", [TeamStatus.FORMING, TeamStatus.APPROVED])
async def test_withdraw_requires_locked_team(client, session, withdrawal_data, state):
    data = withdrawal_data
    (await session.get(Team, data["team_id"])).status = state
    await session.commit()
    assert (await withdraw(client, data, data["application_id"])).status_code == 409
    assert (
        await session.get(Application, data["application_id"])
    ).status == ApplicationStatus.PENDING


@pytest.mark.asyncio
async def test_withdraw_requires_accepted_leader(client, session, withdrawal_data):
    data = withdrawal_data
    membership = await session.scalar(
        select(TeamMember).where(
            TeamMember.team_id == data["team_id"],
            TeamMember.profile_id == data["profiles"][0],
        )
    )
    membership.invitation_status = InvitationStatus.DECLINED
    await session.commit()
    assert (await withdraw(client, data, data["application_id"])).status_code == 403


@pytest.mark.asyncio
async def test_withdraw_allows_archived_topic_and_exhausted_quota(
    client, session, withdrawal_data
):
    data = withdrawal_data
    (await session.get(Topic, data["topics"][0])).status = TopicStatus.ARCHIVED
    (await session.get(SupervisorProfile, data["supervisors"][0])).max_teams = 0
    await session.commit()
    assert (await withdraw(client, data, data["application_id"])).status_code == 200
    assert (await session.get(Topic, data["topics"][0])).status == TopicStatus.ARCHIVED
    assert (await session.get(SupervisorProfile, data["supervisors"][0])).max_teams == 0


@pytest.mark.asyncio
async def test_withdraw_resource_validation(client, withdrawal_data):
    data = withdrawal_data
    assert (await withdraw(client, data, 2147483647)).status_code == 404
    assert (await withdraw(client, data, 0)).status_code == 422


@pytest.mark.asyncio
async def test_withdraw_failure_rolls_back_application_and_team(
    client, session, withdrawal_data, monkeypatch
):
    data = withdrawal_data
    original = session.flush

    async def fail_flush(*args, **kwargs):
        await original(*args, **kwargs)
        raise OperationalError("withdraw", {}, Exception("simulated failure"))

    monkeypatch.setattr(session, "flush", fail_flush)
    assert (await withdraw(client, data, data["application_id"])).status_code == 503
    application = await session.get(Application, data["application_id"])
    assert (
        application.status == ApplicationStatus.PENDING
        and application.decided_at is None
    )
    assert (await session.get(Team, data["team_id"])).status == TeamStatus.LOCKED


@pytest.mark.asyncio
async def test_duplicate_concurrent_withdrawal(concurrent_workflow):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data)
    application_id = await submit(client, data, team_id)
    responses = await compete(
        sessions,
        select(Team).where(Team.id == team_id),
        [lambda: withdraw(client, data, application_id) for _ in range(2)],
    )
    assert sorted(response.status_code for response in responses) == [200, 409]
    async with sessions() as session:
        assert (
            await session.get(Application, application_id)
        ).status == ApplicationStatus.WITHDRAWN
        assert (await session.get(Team, team_id)).status == TeamStatus.FORMING


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["approve", "reject"])
@pytest.mark.parametrize("withdraw_first", [True, False])
async def test_withdraw_serializes_with_supervisor_decision(
    concurrent_workflow, action, withdraw_first
):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data)
    application_id = await submit(client, data, team_id)
    requests = [
        lambda: withdraw(client, data, application_id),
        lambda: client.post(
            f"/api/v1/applications/{application_id}/{action}",
            json={"feedback": "Reviewed"},
            headers=data["supervisor_headers"][0],
        ),
    ]
    if not withdraw_first:
        requests.reverse()
    responses = await compete(
        sessions, select(Team).where(Team.id == team_id), requests, ordered=True
    )
    assert [response.status_code for response in responses] == [200, 409]
    approved = not withdraw_first and action == "approve"
    if withdraw_first:
        expected = ApplicationStatus.WITHDRAWN
    elif approved:
        expected = ApplicationStatus.APPROVED
    else:
        expected = ApplicationStatus.REJECTED
    async with sessions() as session:
        assert (await session.get(Application, application_id)).status == expected
        assert (await session.get(Team, team_id)).status == (
            TeamStatus.APPROVED if approved else TeamStatus.FORMING
        )
        assert (await session.get(Topic, data["topics"][0])).status == (
            TopicStatus.ALLOCATED if approved else TopicStatus.AVAILABLE
        )
        assert await session.scalar(
            select(func.count())
            .select_from(Application)
            .where(Application.status == ApplicationStatus.APPROVED)
        ) == int(approved)


@pytest.mark.asyncio
@pytest.mark.parametrize("withdraw_first", [True, False])
async def test_withdraw_serializes_with_resubmission(
    concurrent_workflow, withdraw_first
):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data)
    application_id = await submit(client, data, team_id)
    requests = [
        lambda: withdraw(client, data, application_id),
        lambda: client.post(
            f"/api/v1/teams/{team_id}/applications",
            json={"topic_id": data["topics"][0], "justification": "Revised scope"},
            headers=data["headers"][0],
        ),
    ]
    if not withdraw_first:
        requests.reverse()
    responses = await compete(
        sessions, select(Team).where(Team.id == team_id), requests, ordered=True
    )
    assert [response.status_code for response in responses] == (
        [200, 201] if withdraw_first else [409, 200]
    )
    async with sessions() as session:
        assert (
            await session.get(Application, application_id)
        ).status == ApplicationStatus.WITHDRAWN
        assert (await session.get(Team, team_id)).status == (
            TeamStatus.LOCKED if withdraw_first else TeamStatus.FORMING
        )
        pending = await session.scalar(
            select(func.count())
            .select_from(Application)
            .where(
                Application.team_id == team_id,
                Application.status == ApplicationStatus.PENDING,
            )
        )
        assert pending == int(withdraw_first)


@pytest.mark.asyncio
@pytest.mark.parametrize("withdraw_first", [True, False])
async def test_withdraw_serializes_with_invitation_acceptance(
    concurrent_workflow, withdraw_first
):
    client, data, sessions = concurrent_workflow
    team_id = await create(client, data)
    invitation_id = await invite(client, data, team_id)
    application_id = await submit(client, data, team_id)
    requests = [
        lambda: withdraw(client, data, application_id),
        lambda: client.post(
            f"/api/v1/invitations/{invitation_id}/accept", headers=data["headers"][1]
        ),
    ]
    if not withdraw_first:
        requests.reverse()
    responses = await compete(
        sessions, select(Team).where(Team.id == team_id), requests, ordered=True
    )
    assert [response.status_code for response in responses] == (
        [200, 200] if withdraw_first else [409, 200]
    )
    async with sessions() as session:
        assert (await session.get(Team, team_id)).status == TeamStatus.FORMING
        member = await session.get(TeamMember, invitation_id)
        assert member.invitation_status == (
            InvitationStatus.ACCEPTED if withdraw_first else InvitationStatus.INVITED
        )
        application = await session.get(Application, application_id)
        assert len(application.submission_snapshot["team"]["members"]) == 1
