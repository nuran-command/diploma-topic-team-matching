from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.core.security import PENDING_ACTIVATION_PASSWORD
from app.models import Application, StudentProfile, StudentSkill, SupervisorProfile, Team, TeamMember, Topic, TopicPrerequisite, TopicRole, User
from app.models.enums import DevelopmentRole, InvitationStatus, TeamStatus, TopicStatus, UserRole
from app.services.matching import compare_team_topic_coverage
from tests.helpers import authorization
from tests.program_helpers import study_program_id
from tests.test_matching import profile, topic
from tests.workflow_helpers import accept, create, invite, workflow_cohort


def test_preview_compares_maximum_levels_thresholds_and_expanded_roles():
    target = topic(prerequisites={1: 3, 2: 4, 3: 5}, roles=("FULLSTACK", "ML", "MOBILE"))
    leader = profile(1, skills={1: 2, 2: 4})
    candidate = profile(2, skills={1: 4, 2: 3, 3: 2, 4: 5})
    result = compare_team_topic_coverage(
        1, [leader], [DevelopmentRole.FRONTEND], candidate, DevelopmentRole.FULLSTACK, target,
    )
    assert [
        (skill.skill_id, skill.before_proficiency, skill.after_proficiency, skill.met_before, skill.met_after)
        for skill in result.skill_requirements
    ] == [(1, 2, 4, False, True), (2, 4, 4, True, True), (3, 0, 2, False, False)]
    assert result.newly_covered_roles == [DevelopmentRole.BACKEND]
    assert result.role_coverage_before.missing_roles == [
        DevelopmentRole.BACKEND, DevelopmentRole.ML, DevelopmentRole.MOBILE,
    ]
    assert result.role_coverage_after.missing_roles == [DevelopmentRole.ML, DevelopmentRole.MOBILE]


def test_preview_with_empty_profiles_and_requirements():
    result = compare_team_topic_coverage(
        1, [profile(1)], [DevelopmentRole.BACKEND], profile(2), DevelopmentRole.FRONTEND,
        topic(roles=()),
    )
    assert not result.skill_requirements and not result.newly_covered_roles
    assert result.role_coverage_before.model_dump() == result.role_coverage_after.model_dump() == {
        "covered_roles": [], "missing_roles": [],
    }


@pytest_asyncio.fixture
async def candidate_preview(client, session, actors, catalog_items):
    data = await workflow_cohort(session)
    team_id = await create(client, data)
    await accept(client, data, await invite(client, data, team_id))
    candidate_id = data["students"][2]
    candidate_profile_id = data["profiles"][2]
    (await session.get(StudentProfile, candidate_profile_id)).primary_role = DevelopmentRole.ML
    topic_id = data["topics"][0]
    first_skill, second_skill = catalog_items["skills"]
    session.add_all([
        StudentSkill(profile_id=data["profiles"][0], skill_id=first_skill, proficiency_level=2),
        StudentSkill(profile_id=data["profiles"][1], skill_id=second_skill, proficiency_level=4),
        StudentSkill(profile_id=candidate_profile_id, skill_id=first_skill, proficiency_level=4),
        StudentSkill(profile_id=candidate_profile_id, skill_id=second_skill, proficiency_level=2),
        TopicPrerequisite(topic_id=topic_id, skill_id=first_skill, min_proficiency=3),
        TopicPrerequisite(topic_id=topic_id, skill_id=second_skill, min_proficiency=4),
        TopicRole(topic_id=topic_id, role=DevelopmentRole.FULLSTACK),
        TopicRole(topic_id=topic_id, role=DevelopmentRole.ML),
        TopicRole(topic_id=topic_id, role=DevelopmentRole.MOBILE),
    ])
    await session.commit()
    return dict(
        **data, team_id=team_id, topic_id=topic_id, candidate_id=candidate_id, candidate_profile_id=candidate_profile_id,
        path=f"/api/v1/recommendations/teams/{team_id}/topics/{topic_id}/candidate-preview",
        params={"candidate_user_id": candidate_id}, skills=catalog_items["skills"],
        admin_headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]),
    )


@pytest.mark.asyncio
async def test_accepted_member_can_preview_candidate_without_changing_team(client, session, candidate_preview):
    data = candidate_preview
    response = await client.get(data["path"], params=data["params"], headers=data["headers"][1])
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["team_id"] == data["team_id"] and result["topic_id"] == data["topic_id"]
    assert result["member_user_ids"] == data["students"][:2]
    assert result["candidate_user_id"] == data["candidate_id"] and result["candidate_role"] == "ML"
    assert result["role_coverage_before"] == {"covered_roles": ["BACKEND", "FRONTEND"], "missing_roles": ["ML", "MOBILE"]}
    assert result["role_coverage_after"] == {"covered_roles": ["BACKEND", "FRONTEND", "ML"], "missing_roles": ["MOBILE"]}
    assert result["newly_covered_roles"] == ["ML"]
    skills = {item["skill_id"]: item for item in result["skill_requirements"]}
    first_skill, second_skill = data["skills"]
    assert skills[first_skill] == {
        "skill_id": first_skill, "name": "Python", "min_proficiency": 3,
        "before_proficiency": 2, "after_proficiency": 4, "met_before": False, "met_after": True,
    }
    assert skills[second_skill]["before_proficiency"] == skills[second_skill]["after_proficiency"] == 4
    assert not {"email", "gpa", "student_id", "hashed_password", "profile"} & result.keys()
    assert (await session.get(Team, data["team_id"])).status == TeamStatus.FORMING
    assert (await session.get(Topic, data["topic_id"])).status == TopicStatus.AVAILABLE
    assert await session.scalar(select(func.count()).select_from(TeamMember)) == 2
    assert await session.scalar(select(func.count()).select_from(Application)) == 0


@pytest.mark.asyncio
async def test_candidate_role_override_and_pending_invitation_role(client, session, candidate_preview):
    data = candidate_preview
    headers = data["headers"][0]
    params = {**data["params"], "role_in_team": "MOBILE"}
    response = await client.get(data["path"], params=params, headers=headers)
    assert response.status_code == 200 and response.json()["newly_covered_roles"] == ["MOBILE"]

    invitation = await client.post(
        f"/api/v1/teams/{data['team_id']}/invitations", headers=headers,
        json={"user_id": data["candidate_id"], "role_in_team": "MOBILE"},
    )
    assert invitation.status_code == 201, invitation.text
    response = await client.get(data["path"], params=data["params"], headers=headers)
    assert response.status_code == 200 and response.json()["newly_covered_roles"] == ["MOBILE"]
    assert response.json()["member_user_ids"] == data["students"][:2]
    conflict = await client.get(data["path"], params={**data["params"], "role_in_team": "ML"}, headers=headers)
    assert conflict.status_code == 409
    member = await session.get(TeamMember, invitation.json()["id"])
    assert member.invitation_status == InvitationStatus.INVITED and member.role_in_team == DevelopmentRole.MOBILE


@pytest.mark.asyncio
async def test_preview_requires_an_accepted_student_member(client, candidate_preview):
    data = candidate_preview
    await invite(client, data, data["team_id"], recipient=3)
    for headers, code in (
        ({}, 401), (data["headers"][4], 403), (data["headers"][3], 403),
        (data["supervisor_headers"][0], 403), (data["admin_headers"], 403),
    ):
        response = await client.get(data["path"], params=data["params"], headers=headers)
        assert response.status_code == code, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["locked", "approved", "team full", "topic full", "archived", "allocated", "quota", "supervisor"])
async def test_preview_requires_a_forming_team_and_eligible_topic(client, session, candidate_preview, state):
    data = candidate_preview
    team = await session.get(Team, data["team_id"])
    target = await session.get(Topic, data["topic_id"])
    if state == "locked":
        team.status = TeamStatus.LOCKED
    elif state == "approved":
        team.status = TeamStatus.APPROVED
    elif state == "team full":
        team.max_team_size = 2
    elif state == "topic full":
        target.max_team_size = 2
    elif state == "archived":
        target.status = TopicStatus.ARCHIVED
    elif state == "allocated":
        target.status = TopicStatus.ALLOCATED
    elif state == "quota":
        (await session.get(SupervisorProfile, data["supervisors"][0])).max_teams = 0
    else:
        (await session.get(User, data["supervisors"][0])).deactivated_at = datetime.now(timezone.utc)
    await session.commit()
    response = await client.get(data["path"], params=data["params"], headers=data["headers"][0])
    assert response.status_code == 409, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(("state", "status"), [
    ("other program", 409), ("unconfirmed", 409), ("team leader", 409), ("other member", 409),
    ("own member", 409), ("declined", 409), ("deactivated", 404), ("pending activation", 404), ("staff", 404),
])
async def test_preview_candidate_eligibility(client, session, candidate_preview, state, status):
    data = candidate_preview
    candidate_id = data["candidate_id"]
    candidate = await session.get(StudentProfile, data["candidate_profile_id"])
    user = await session.get(User, candidate_id)
    if state == "other program":
        candidate.program_id = await study_program_id(session, "CS")
    elif state == "unconfirmed":
        candidate.program_id = None
    elif state == "team leader":
        await create(client, data, student=2)
    elif state == "other member":
        other_team = await create(client, data, student=3)
        invitation_id = await invite(client, data, other_team, leader=3, recipient=2)
        await accept(client, data, invitation_id, recipient=2)
    elif state == "own member":
        candidate_id = data["students"][1]
    elif state == "declined":
        invitation_id = await invite(client, data, data["team_id"], recipient=2)
        declined = await client.post(f"/api/v1/invitations/{invitation_id}/decline", headers=data["headers"][2])
        assert declined.status_code == 200, declined.text
    elif state == "deactivated":
        user.deactivated_at = datetime.now(timezone.utc)
    elif state == "pending activation":
        user.hashed_password = PENDING_ACTIVATION_PASSWORD
    else:
        user.role = UserRole.SUPERVISOR
    await session.commit()
    response = await client.get(data["path"], params={"candidate_user_id": candidate_id}, headers=data["headers"][0])
    assert response.status_code == status, response.text


@pytest.mark.asyncio
async def test_preview_validates_urls_and_missing_resources(client, candidate_preview):
    data = candidate_preview
    path = data["path"]
    headers = data["headers"][0]
    for url in (path.replace(f"/teams/{data['team_id']}/", "/teams/2147483647/"),
                path.replace(f"/topics/{data['topic_id']}/", "/topics/2147483647/")):
        response = await client.get(url, params=data["params"], headers=headers)
        assert response.status_code == 404, response.text
    missing = await client.get(path, params={"candidate_user_id": 2147483647}, headers=headers)
    assert missing.status_code == 404
    for params in ({}, {"candidate_user_id": 0}, {"candidate_user_id": 2147483648},
                   {**data["params"], "role_in_team": "UNKNOWN"}):
        response = await client.get(path, params=params, headers=headers)
        assert response.status_code == 422, response.text
