from time import perf_counter

import pytest
import pytest_asyncio
from sqlalchemy import event, func, select

from app.models import Application, StudentInterest, StudentProfile, StudentSkill, SupervisorProfile, Team, TeamMember, Topic, TopicInterest, TopicPrerequisite, TopicRole
from app.models.enums import DevelopmentRole, TeamStatus, TopicStatus, UserRole
from app.services.matching import rank_team_topics, topic_recommendation
from tests.helpers import authorization
from tests.test_matching import profile, topic
from tests.workflow_helpers import accept, create, invite, workflow_cohort


def test_team_formula_union_maximum_roles_and_sources():
    context = [profile(1, skills={1: 3}, interests=(1,)), profile(2, skills={1: 1, 2: 4}, interests=(2,))]
    target = topic(prerequisites={1: 3, 2: 4}, roles=("BACKEND", "FRONTEND"), interests=(1, 2))
    result = rank_team_topics(context, [DevelopmentRole.BACKEND, DevelopmentRole.FRONTEND], [target])[0]
    assert result.score == 100 and topic_recommendation(context[0], target).score < result.score
    explanation = result.explainability
    assert explanation.version == "team-v1" and explanation.missing_roles == []
    assert explanation.covered_roles == ["BACKEND", "FRONTEND"]
    assert [item.model_dump() for item in explanation.skill_sources] == [{"skill_id": 1, "proficiency": 3, "user_ids": [1]}, {"skill_id": 2, "proficiency": 4, "user_ids": [2]}]
    assert sum(explanation.contributions.model_dump().values()) == result.score
    assert sum(explanation.weights.model_dump().values()) == 1


def test_team_role_duplicates_fullstack_empty_profiles_and_stable_order():
    target = topic(2, {1: 5}, roles=("BACKEND", "FRONTEND", "ML"))
    context = [profile(1, skills={1: 1}), profile(2, skills={1: 1})]
    result = rank_team_topics(context, [DevelopmentRole.FULLSTACK, DevelopmentRole.BACKEND], [target, target.model_copy(update={"id": 1})])
    assert [item.topic.id for item in result] == [1, 2]
    assert result[0].explainability.role_balance_score == pytest.approx(200 / 3, abs=0.0001)
    assert result[0].explainability.missing_roles == ["ML"]
    assert result[0].explainability.prerequisite_gaps == ["Skill 1"]
    assert result[0].explainability.skill_sources[0].proficiency == 1
    assert result[0].explainability.skill_sources[0].user_ids == [1, 2]
    empty = rank_team_topics([profile(interests=())], [DevelopmentRole.BACKEND], [topic(roles=(), interests=())])[0]
    assert empty.score == 0 and empty.explainability.warnings
    assert rank_team_topics(context, [DevelopmentRole.BACKEND] * 2, [target.model_copy(update={"max_team_size": 1})]) == []


def test_team_hand_calculation_and_500_topic_performance():
    context = [profile(1, skills={1: 3}), profile(2, skills={2: 4}, interests=(2,))]
    target = topic(prerequisites={1: 5}, roles=("BACKEND", "ML"), interests=(1, 3))
    result = rank_team_topics(context, [DevelopmentRole.BACKEND] * 2, [target])[0]
    assert result.score == pytest.approx(21.6 + 7.5 + 8.3333)
    topics = [target.model_copy(update={"id": index}) for index in range(500)]
    start = perf_counter()
    assert len(rank_team_topics(context, [DevelopmentRole.BACKEND] * 2, topics)) == 500
    assert perf_counter() - start < 3


@pytest_asyncio.fixture
async def team_topics(client, session, catalog_items, actors):
    data = await workflow_cohort(session)
    team_id = await create(client, data)
    await accept(client, data, await invite(client, data, team_id))
    await invite(client, data, team_id, recipient=2)
    skills, interests = catalog_items["skills"], catalog_items["interests"]
    session.add_all([StudentSkill(profile_id=data["profiles"][0], skill_id=skills[0], proficiency_level=3), StudentSkill(profile_id=data["profiles"][1], skill_id=skills[1], proficiency_level=4), StudentSkill(profile_id=data["profiles"][2], skill_id=skills[0], proficiency_level=5)])
    for index in range(2):
        session.add(StudentInterest(profile_id=data["profiles"][index], interest_id=interests[index]))
        session.add(TopicInterest(topic_id=data["topics"][0], interest_id=interests[index]))
        session.add(TopicPrerequisite(topic_id=data["topics"][0], skill_id=skills[index], min_proficiency=3 + index))
    session.add_all([TopicRole(topic_id=data["topics"][0], role=DevelopmentRole.BACKEND), TopicRole(topic_id=data["topics"][0], role=DevelopmentRole.FRONTEND)])
    (await session.get(Topic, data["topics"][1])).max_team_size = 1
    (await session.get(Topic, data["topics"][2])).status = TopicStatus.ARCHIVED
    (await session.get(SupervisorProfile, data["supervisors"][1])).max_teams = 0
    await session.commit()
    data["path"] = f"/api/v1/recommendations/teams/{team_id}/topics"
    data["team_id"] = team_id
    data["actors"] = actors
    return data


@pytest.mark.asyncio
async def test_team_api_accepted_roster_eligibility_explanations_and_read_only(client, session, team_topics):
    data = team_topics
    first = await client.get(data["path"], headers=data["headers"][0])
    second = await client.get(data["path"], headers=data["headers"][1])
    assert first.status_code == second.status_code == 200 and first.json() == second.json()
    body = first.json()
    assert body["team_id"] == data["team_id"] and body["member_user_ids"] == data["students"][:2]
    assert body["total"] == 1 and body["items"][0]["topic"]["id"] == data["topics"][0]
    item = body["items"][0]
    assert item["score"] == 100 and item["explainability"]["skill_sources"][0]["proficiency"] == 3
    assert "email" not in str(body) and "hashed_password" not in str(body)
    individual = await client.get("/api/v1/recommendations/topics", headers=data["headers"][0])
    own = next(item for item in individual.json()["items"] if item["topic"]["id"] == data["topics"][0])
    assert own["score"] < 100 and "team_id" not in individual.json()
    assert (await session.get(Team, data["team_id"])).status == TeamStatus.FORMING
    assert await session.scalar(select(func.count()).select_from(Application)) == 0
    page = await client.get(data["path"] + "?offset=1&limit=1", headers=data["headers"][0])
    assert page.json()["total"] == 1 and page.json()["items"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("actor", ["anonymous", "invited", "outsider", "supervisor", "admin"])
async def test_team_recommendation_access(client, team_topics, actor):
    data = team_topics
    headers = {"anonymous": {}, "invited": data["headers"][2], "outsider": data["headers"][3], "supervisor": authorization(data["actors"][UserRole.SUPERVISOR]), "admin": authorization(data["actors"][UserRole.DEPARTMENT_ADMIN])}[actor]
    assert (await client.get(data["path"], headers=headers)).status_code == (401 if actor == "anonymous" else 403)


@pytest.mark.asyncio
@pytest.mark.parametrize("state", [TeamStatus.LOCKED, TeamStatus.APPROVED])
async def test_team_state_guard(client, session, team_topics, state):
    data = team_topics
    (await session.get(Team, data["team_id"])).status = state
    await session.commit()
    assert (await client.get(data["path"], headers=data["headers"][0])).status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", ["program", "leader", "role"])
async def test_team_integrity_guard(client, session, team_topics, invalid):
    data = team_topics
    if invalid == "program":
        (await session.get(StudentProfile, data["profiles"][1])).program_id = None
    elif invalid == "leader":
        member = await session.scalar(select(TeamMember).where(TeamMember.profile_id == data["profiles"][0]))
        await session.delete(member)
    else:
        from app.models import User
        (await session.get(User, data["students"][0])).role = UserRole.SUPERVISOR
    await session.commit()
    assert (await client.get(data["path"], headers=data["headers"][1])).status_code == 409


@pytest.mark.asyncio
async def test_team_missing_id_and_pagination_validation(client, team_topics):
    data = team_topics
    assert (await client.get("/api/v1/recommendations/teams/2147483647/topics", headers=data["headers"][0])).status_code == 404
    for path in ("/api/v1/recommendations/teams/0/topics", data["path"] + "?limit=101", data["path"] + "?offset=-1"):
        assert (await client.get(path, headers=data["headers"][0])).status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [1, 3])
async def test_solo_and_full_teams_can_rank_topics(client, session, team_topics, size):
    data = team_topics
    if size == 1:
        team_id = await create(client, data, student=4, size=1)
        headers = data["headers"][4]
    else:
        invitation_id = await session.scalar(select(TeamMember.id).where(TeamMember.team_id == data["team_id"], TeamMember.profile_id == data["profiles"][2]))
        await accept(client, data, invitation_id, recipient=2)
        team_id, headers = data["team_id"], data["headers"][2]
    response = await client.get(f"/api/v1/recommendations/teams/{team_id}/topics", headers=headers)
    assert response.status_code == 200 and len(response.json()["member_user_ids"]) == size
    assert response.json()["items"] and all(item["topic"]["max_team_size"] >= size for item in response.json()["items"])


@pytest.mark.asyncio
async def test_500_team_topic_api_batched_reads(client, session, team_topics):
    data = team_topics
    session.add_all(Topic(supervisor_id=data["supervisors"][0], title=f"Benchmark {index}", description="Description", expected_deliverables="Results", max_team_size=3) for index in range(500))
    await session.commit()
    statements = []
    connection = await session.connection()

    def record_queries(connection, cursor, statement, *args):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(connection.sync_connection, "after_cursor_execute", record_queries)
    try:
        start = perf_counter()
        response = await client.get(data["path"] + "?limit=100", headers=data["headers"][0])
        elapsed = perf_counter() - start
    finally:
        event.remove(connection.sync_connection, "after_cursor_execute", record_queries)
    assert response.status_code == 200 and response.json()["total"] == 501 and len(response.json()["items"]) == 100
    assert elapsed < 3 and len(statements) <= 16
    print(f"Team topic API: {elapsed:.4f}s, {len(statements)} SELECTs, 501 topics")
