from datetime import datetime, timezone
from time import perf_counter
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import event

from app.models import Application, StudentInterest, StudentProfile, StudentSkill, SupervisorProfile, Team, TeamMember, Topic, TopicInterest, TopicPrerequisite, TopicRole, User
from app.models.enums import ApplicationStatus, DevelopmentRole, InvitationStatus, TeamStatus, TopicStatus, UserRole
from tests.helpers import authorization
from tests.program_helpers import study_program_id


@pytest_asyncio.fixture
async def matching_data(session, actors, catalog_items):
    program_id = await study_program_id(session)
    users = [actors[UserRole.STUDENT], *[User(email=f"matching-{i}@astanait.edu.kz", full_name=f"Student {i}", hashed_password="hash", role=UserRole.STUDENT) for i in range(1, 5)]]
    session.add_all(users[1:])
    await session.flush()
    profiles = [StudentProfile(user_id=user.id, student_id=f"MATCH-{index}", primary_role=role, program_id=program_id) for index, (user, role) in enumerate(zip(users, [DevelopmentRole.BACKEND, DevelopmentRole.FRONTEND, DevelopmentRole.BACKEND, DevelopmentRole.ML, DevelopmentRole.MOBILE]))]
    session.add_all(profiles)
    quota = await session.get(SupervisorProfile, actors[UserRole.SUPERVISOR].id)
    quota.max_teams = 1
    topics = [Topic(supervisor_id=quota.user_id, title=f"Topic {index}", description="Description", expected_deliverables="Results", status=status) for index, status in enumerate([TopicStatus.AVAILABLE, TopicStatus.AVAILABLE, TopicStatus.ARCHIVED, TopicStatus.ALLOCATED])]
    session.add_all(topics)
    await session.flush()
    for index, item in enumerate(profiles):
        skill = catalog_items["skills"][0 if index in (0, 2) else 1]
        session.add(StudentSkill(profile_id=item.id, skill_id=skill, proficiency_level=5))
        session.add(StudentInterest(profile_id=item.id, interest_id=catalog_items["interests"][0]))
    for item in topics:
        session.add_all([TopicPrerequisite(topic_id=item.id, skill_id=catalog_items["skills"][0], min_proficiency=5), TopicRole(topic_id=item.id, role=DevelopmentRole.BACKEND), TopicInterest(topic_id=item.id, interest_id=catalog_items["interests"][0])])
    await session.commit()
    return profiles, topics


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["topics", "teammates"])
@pytest.mark.parametrize("role", [None, UserRole.SUPERVISOR, UserRole.DEPARTMENT_ADMIN])
async def test_recommendation_access(client, actors, endpoint, role):
    response = await client.get(f"/api/v1/recommendations/{endpoint}", headers=authorization(actors[role]) if role else {})
    assert response.status_code == (401 if role is None else 403)


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["topics", "teammates"])
async def test_missing_profile(client, actors, endpoint):
    response = await client.get(f"/api/v1/recommendations/{endpoint}", headers=authorization(actors[UserRole.STUDENT]))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_topic_ranking_pagination_and_quota_exclusion(client, session, actors, matching_data):
    profiles, topics = matching_data
    headers = authorization(actors[UserRole.STUDENT])
    response = await client.get("/api/v1/recommendations/topics?limit=1&offset=1", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2 and data["items"][0]["topic"]["id"] == topics[1].id
    assert data["items"][0]["score"] == 100
    assert data["items"][0]["explainability"]["matched_skills"] == ["Python"]
    quota = await session.get(SupervisorProfile, actors[UserRole.SUPERVISOR].id)
    assert quota.max_teams == 1
    team = Team(name="Allocated", leader_id=profiles[4].id)
    session.add(team)
    await session.flush()
    now = datetime.now(timezone.utc)
    session.add(Application(team_id=team.id, topic_id=topics[3].id, justification="Approved", status=ApplicationStatus.APPROVED, submitted_at=now, decided_at=now))
    await session.commit()
    assert (await client.get("/api/v1/recommendations/topics", headers=headers)).json()["total"] == 0


@pytest.mark.asyncio
async def test_pending_application_does_not_consume_quota(client, session, actors, matching_data):
    profiles, topics = matching_data
    team = Team(name="Pending", leader_id=profiles[4].id)
    session.add(team)
    await session.flush()
    session.add(Application(team_id=team.id, topic_id=topics[0].id, justification="Pending"))
    await session.commit()
    response = await client.get("/api/v1/recommendations/topics", headers=authorization(actors[UserRole.STUDENT]))
    assert response.json()["total"] == 2


@pytest.mark.asyncio
async def test_teammate_ranking_privacy_and_assignment_filter(client, session, actors, matching_data):
    profiles, _ = matching_data
    team = Team(name="Other team", leader_id=profiles[4].id)
    session.add(team)
    await session.flush()
    session.add_all([TeamMember(team_id=team.id, profile_id=profiles[3].id, role_in_team=DevelopmentRole.ML, invitation_status=InvitationStatus.ACCEPTED), TeamMember(team_id=team.id, profile_id=profiles[1].id, role_in_team=DevelopmentRole.FRONTEND, invitation_status=InvitationStatus.INVITED)])
    await session.commit()
    response = await client.get("/api/v1/recommendations/teammates", headers=authorization(actors[UserRole.STUDENT]))
    assert response.status_code == 200
    data = response.json()
    assert data["team_id"] is None
    assert [item["profile"]["user_id"] for item in data["items"]] == [profiles[1].user_id, profiles[2].user_id]
    assert data["items"][0]["score"] == 100
    for item in data["items"]:
        assert not {"email", "gpa", "student_id", "hashed_password"} & item["profile"].keys()


@pytest.mark.asyncio
async def test_incomplete_team_context_uses_roster_roles(client, session, actors, matching_data):
    profiles, _ = matching_data
    team = Team(name="My team", leader_id=profiles[0].id, max_team_size=3)
    session.add(team)
    await session.flush()
    session.add_all([TeamMember(team_id=team.id, profile_id=profiles[0].id, role_in_team=DevelopmentRole.BACKEND, invitation_status=InvitationStatus.ACCEPTED), TeamMember(team_id=team.id, profile_id=profiles[2].id, role_in_team=DevelopmentRole.FRONTEND, invitation_status=InvitationStatus.ACCEPTED)])
    await session.commit()
    response = await client.get("/api/v1/recommendations/teammates", headers=authorization(actors[UserRole.STUDENT]))
    assert response.status_code == 200 and response.json()["team_id"] == team.id
    items = response.json()["items"]
    assert items[0]["profile"]["primary_role"] in ("ML", "MOBILE")
    frontend = next(item for item in items if item["profile"]["primary_role"] == "FRONTEND")
    assert frontend["explainability"]["role_balance_score"] == 0
    member_response = await client.get("/api/v1/recommendations/teammates", headers=authorization(SimpleNamespace(id=profiles[2].user_id)))
    assert member_response.json()["team_id"] == team.id


@pytest.mark.asyncio
async def test_conflicting_team_context(client, session, actors, matching_data):
    profiles, _ = matching_data
    session.add_all([Team(name="First", leader_id=profiles[0].id), Team(name="Second", leader_id=profiles[0].id)])
    await session.commit()
    response = await client.get("/api/v1/recommendations/teammates", headers=authorization(actors[UserRole.STUDENT]))
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_empty_profile_and_empty_pages(client, session, actors, matching_data):
    from sqlalchemy import delete

    profiles, _ = matching_data
    await session.execute(delete(StudentSkill).where(StudentSkill.profile_id == profiles[0].id))
    await session.execute(delete(StudentInterest).where(StudentInterest.profile_id == profiles[0].id))
    await session.commit()
    headers = authorization(actors[UserRole.STUDENT])
    response = await client.get("/api/v1/recommendations/topics", headers=headers)
    item = response.json()["items"][0]
    assert response.status_code == 200 and item["score"] == 15
    assert item["explainability"]["warnings"] and item["explainability"]["skill_score"] == 0
    for endpoint in ("topics", "teammates"):
        response = await client.get(f"/api/v1/recommendations/{endpoint}?offset=100", headers=headers)
        assert response.status_code == 200 and response.json()["items"] == []
    response = await client.get("/api/v1/recommendations/teammates?limit=1&offset=1", headers=headers)
    all_items = (await client.get("/api/v1/recommendations/teammates", headers=headers)).json()["items"]
    assert response.json()["items"] == all_items[1:2]


@pytest.mark.asyncio
@pytest.mark.parametrize("status,size", [(TeamStatus.FORMING, 2), (TeamStatus.LOCKED, 3), (TeamStatus.APPROVED, 3)])
async def test_full_or_closed_team(client, session, actors, matching_data, status, size):
    profiles, _ = matching_data
    team = Team(name="Closed", leader_id=profiles[0].id, status=status, max_team_size=size)
    session.add(team)
    await session.flush()
    session.add(TeamMember(team_id=team.id, profile_id=profiles[1].id, role_in_team=DevelopmentRole.FRONTEND, invitation_status=InvitationStatus.ACCEPTED))
    await session.commit()
    assert (await client.get("/api/v1/recommendations/teammates", headers=authorization(actors[UserRole.STUDENT]))).status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["topics", "teammates"])
@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "limit=hello"])
async def test_pagination_validation(client, actors, endpoint, query):
    response = await client.get(f"/api/v1/recommendations/{endpoint}?{query}", headers=authorization(actors[UserRole.STUDENT]))
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_500_profile_api_performance(client, session, actors, catalog_items):
    program_id = await study_program_id(session)
    users = [User(email=f"cohort-{index}@astanait.edu.kz", full_name=f"Candidate {index}", hashed_password="hash", role=UserRole.STUDENT) for index in range(500)]
    session.add_all(users)
    await session.flush()
    profiles = [StudentProfile(user_id=user.id, student_id=f"COHORT-{index}", primary_role=DevelopmentRole.FRONTEND, program_id=program_id) for index, user in enumerate([actors[UserRole.STUDENT], *users])]
    session.add_all(profiles)
    await session.flush()
    for index, item in enumerate(profiles):
        session.add_all(StudentSkill(profile_id=item.id, skill_id=skill_id, proficiency_level=1 + index % 5) for skill_id in catalog_items["skills"])
        session.add_all(StudentInterest(profile_id=item.id, interest_id=interest_id) for interest_id in catalog_items["interests"])
    await session.commit()
    timings, queries = [], []
    connection = await session.connection()

    def count_query(*args):
        queries.append(1)

    event.listen(connection.sync_connection, "after_cursor_execute", count_query)
    try:
        for _ in range(3):
            queries.clear()
            started = perf_counter()
            response = await client.get("/api/v1/recommendations/teammates?limit=100", headers=authorization(actors[UserRole.STUDENT]))
            timings.append(perf_counter() - started)
            assert response.status_code == 200 and response.json()["total"] == 500
            assert len(response.json()["items"]) == 100
            assert len(queries) <= 10
    finally:
        event.remove(connection.sync_connection, "after_cursor_execute", count_query)
    print(f"500-profile API timings: {timings}; SQL reads: {len(queries)}")
    assert max(timings) < 3.0
