import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, OperationalError

from app.models import Application, Skill, StudentProfile, StudentSkill, Topic
from tests.test_application_team_review import review_data
from tests.workflow_helpers import accept, submit


@pytest.mark.asyncio
async def test_snapshot_captures_accepted_public_profiles_and_topic(
    client, session, review_data
):
    data = review_data
    path = f"/api/v1/applications/{data['application_id']}/snapshot"
    response = await client.get(path, headers=data["supervisor_headers"][0])
    assert response.status_code == 200
    snapshot = response.json()["snapshot"]
    assert snapshot["version"] == "v1" and snapshot["captured_at"]
    assert snapshot["team"]["id"] == data["team_id"]
    assert snapshot["topic"]["id"] == data["topics"][0]
    members = snapshot["team"]["members"]
    assert [item["profile"]["user_id"] for item in members] == data["students"][:2]
    assert [item["is_leader"] for item in members] == [True, False]
    assert members[0]["profile"]["skills"][0]["proficiency"] == 4
    assert members[0]["profile"]["program"]["code"] == "SE"
    for member in members:
        assert (
            not {"email", "student_id", "gpa", "hashed_password"}
            & member["profile"].keys()
        )
    for headers in data["headers"][:2]:
        assert (await client.get(path, headers=headers)).json() == response.json()
    stored = await session.scalar(
        select(Application.submission_snapshot).where(
            Application.id == data["application_id"]
        )
    )
    assert stored == snapshot


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "actor", ["anonymous", "invited", "outsider", "foreign_supervisor", "admin"]
)
async def test_snapshot_access(client, review_data, actor):
    data = review_data
    headers = {
        "anonymous": {},
        "invited": data["headers"][2],
        "outsider": data["headers"][4],
        "foreign_supervisor": data["supervisor_headers"][1],
        "admin": data["admin_headers"],
    }[actor]
    response = await client.get(
        f"/api/v1/applications/{data['application_id']}/snapshot", headers=headers
    )
    assert response.status_code == (401 if actor == "anonymous" else 403)


@pytest.mark.asyncio
async def test_snapshot_survives_edits_rejection_and_resubmission(
    client, session, review_data
):
    data = review_data
    path = f"/api/v1/applications/{data['application_id']}"
    headers = data["supervisor_headers"][0]
    before = (await client.get(path + "/snapshot", headers=headers)).json()
    assert (
        await client.post(
            path + "/reject", headers=headers, json={"feedback": "Revised scope"}
        )
    ).status_code == 200
    profile = await session.get(StudentProfile, data["profiles"][0])
    profile.bio = "Updated biography"
    skill = await session.scalar(
        select(StudentSkill).where(StudentSkill.profile_id == profile.id)
    )
    skill.proficiency_level = 1
    (await session.get(Skill, skill.skill_id)).name = "Updated skill label"
    topic = await session.get(Topic, data["topics"][0])
    topic.title = "Revised topic title"
    await session.commit()
    await accept(client, data, data["pending_invitation"], recipient=2)
    new_id = await submit(client, data, data["team_id"])
    newer = (
        await client.get(f"/api/v1/applications/{new_id}/snapshot", headers=headers)
    ).json()["snapshot"]
    assert (await client.get(path + "/snapshot", headers=headers)).json() == before
    assert len(newer["team"]["members"]) == 3
    assert newer["topic"]["title"] == "Revised topic title"
    assert newer["team"]["members"][0]["profile"]["skills"][0]["proficiency"] == 1
    current = (await client.get(path + "/team", headers=headers)).json()
    assert len(current["members"]) == 3 and current["roster_source"] == "current"
    assert (
        await client.post(
            f"/api/v1/applications/{new_id}/approve", headers=headers, json={}
        )
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/applications/{new_id}/snapshot", headers=headers)
    ).json()["snapshot"] == newer


@pytest.mark.asyncio
@pytest.mark.parametrize("replacement", [None, {}])
async def test_database_prevents_snapshot_replacement(
    session, review_data, replacement
):
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(
                update(Application)
                .where(Application.id == review_data["application_id"])
                .values(submission_snapshot=replacement)
            )


@pytest.mark.asyncio
async def test_missing_snapshot_is_explicit_and_not_backfilled(
    client, session, review_data
):
    data = review_data
    legacy = Application(
        team_id=data["team_id"],
        topic_id=data["topics"][1],
        justification="Older record",
    )
    from app.models.enums import ApplicationStatus
    from datetime import datetime, timezone

    legacy.status = ApplicationStatus.REJECTED
    legacy.feedback = "Legacy decision"
    legacy.decided_at = datetime.now(timezone.utc)
    legacy.submitted_at = legacy.decided_at
    session.add(legacy)
    await session.commit()
    response = await client.get(
        f"/api/v1/applications/{legacy.id}/snapshot",
        headers=data["supervisor_headers"][0],
    )
    assert response.json() == {"application_id": legacy.id, "snapshot": None}
    assert (
        await client.get(
            "/api/v1/applications/2147483647/snapshot",
            headers=data["supervisor_headers"][0],
        )
    ).status_code == 404


@pytest.mark.asyncio
async def test_snapshot_failure_rolls_back_submission(
    client, session, review_data, monkeypatch
):
    from app.services import applications
    from app.models import Team
    from app.models.enums import TeamStatus

    data = review_data
    headers = data["supervisor_headers"][0]
    assert (
        await client.post(
            f"/api/v1/applications/{data['application_id']}/reject",
            headers=headers,
            json={"feedback": "Retry later"},
        )
    ).status_code == 200

    async def fail_capture(*args):
        raise OperationalError("snapshot", {}, Exception("simulated failure"))

    monkeypatch.setattr(applications, "capture_snapshot", fail_capture)
    result = await client.post(
        f"/api/v1/teams/{data['team_id']}/applications",
        headers=data["headers"][0],
        json={"topic_id": data["topics"][0], "justification": "Retry"},
    )
    assert result.status_code == 503
    assert (await session.get(Team, data["team_id"])).status == TeamStatus.FORMING


@pytest.mark.asyncio
async def test_topic_requirements_are_frozen(
    client, session, review_data, catalog_items
):
    data = review_data
    headers = data["supervisor_headers"][0]
    path = f"/api/v1/applications/{data['application_id']}"
    assert (
        await client.post(
            path + "/reject", headers=headers, json={"feedback": "New requirements"}
        )
    ).status_code == 200
    topic_id = data["topics"][0]
    body = {
        "title": "Frozen title",
        "description": "Frozen description",
        "expected_deliverables": "Prototype",
        "max_team_size": 3,
        "prerequisites": [
            {"skill_id": catalog_items["skills"][0], "min_proficiency": 3}
        ],
        "required_roles": ["BACKEND"],
        "interest_ids": catalog_items["interests"],
    }
    assert (
        await client.put(f"/api/v1/topics/{topic_id}", headers=headers, json=body)
    ).status_code == 200
    app_id = await submit(client, data, data["team_id"])
    result = (
        await client.get(f"/api/v1/applications/{app_id}/snapshot", headers=headers)
    ).json()["snapshot"]
    assert result["topic"]["prerequisites"][0]["min_proficiency"] == 3
    assert result["topic"]["required_roles"] == ["BACKEND"]
    assert len(result["topic"]["interests"]) == 2
    skill = await session.get(Skill, catalog_items["skills"][0])
    skill.name = "Renamed after submission"
    await session.commit()
    frozen = (
        await client.get(f"/api/v1/applications/{app_id}/snapshot", headers=headers)
    ).json()["snapshot"]
    assert frozen == result
