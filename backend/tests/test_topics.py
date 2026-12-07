import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.models import SupervisorProfile, Topic, TopicInterest, TopicPrerequisite, TopicRole, User
from app.models.enums import TopicStatus, UserRole
from tests.helpers import authorization


@pytest.fixture
def topic_data(catalog_items):
    return {"title": "Intelligent diploma platform", "description": "Select project topics and teammates", "expected_deliverables": "Web app and evaluation", "max_team_size": 3, "prerequisites": [{"skill_id": catalog_items["skills"][0], "min_proficiency": 3}], "required_roles": ["BACKEND", "FRONTEND"], "interest_ids": [catalog_items["interests"][0]]}


@pytest_asyncio.fixture
async def saved_topic(client, actors, topic_data):
    response = await client.post("/api/v1/topics", json=topic_data, headers=authorization(actors[UserRole.SUPERVISOR]))
    assert response.status_code == 201, response.text
    return response.json()


@pytest_asyncio.fixture
async def other_supervisor(session):
    user = User(email="other-supervisor@astanait.edu.kz", full_name="Other supervisor", hashed_password="hash", role=UserRole.SUPERVISOR)
    session.add(user)
    await session.flush()
    session.add(SupervisorProfile(user_id=user.id, max_teams=2))
    await session.commit()
    return user


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, *UserRole])
async def test_topic_creation_access(client, session, actors, topic_data, role):
    response = await client.post("/api/v1/topics", json=topic_data, headers=authorization(actors[role]) if role else {})
    expected = 401 if role is None else 201 if role == UserRole.SUPERVISOR else 403
    assert response.status_code == expected
    assert await session.scalar(select(func.count()).select_from(Topic)) == (1 if expected == 201 else 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, *UserRole])
async def test_topic_reads_require_authentication(client, actors, saved_topic, role):
    headers = authorization(actors[role]) if role else {}
    for path in ("/api/v1/topics", f"/api/v1/topics/{saved_topic['id']}"):
        response = await client.get(path, headers=headers)
        assert response.status_code == (200 if role else 401)


@pytest.mark.asyncio
async def test_topic_fields_and_current_supervisor_quota(client, actors, saved_topic):
    assert saved_topic["prerequisites"][0]["name"] == "Python"
    assert saved_topic["prerequisites"][0]["min_proficiency"] == 3
    assert saved_topic["required_roles"] == ["BACKEND", "FRONTEND"]
    assert saved_topic["interests"][0]["name"] == "Data Science"
    supervisor_id = saved_topic["supervisor_id"]
    assert saved_topic["supervisor"]["remaining_teams"] == 0
    response = await client.put(f"/api/v1/admin/supervisors/{supervisor_id}/quota", json={"max_teams": 4}, headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 200
    detail = await client.get(f"/api/v1/topics/{saved_topic['id']}", headers=authorization(actors[UserRole.STUDENT]))
    assert detail.json()["supervisor"]["remaining_teams"] == 4
    assert detail.json()["supervisor"]["approved_teams"] == 0
    assert "pending_applications" not in detail.json()["supervisor"]


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["update", "archive"])
@pytest.mark.parametrize("role", [None, UserRole.STUDENT, UserRole.DEPARTMENT_ADMIN, "OTHER_SUPERVISOR"])
async def test_topic_writes_enforce_strict_ownership(client, session, actors, other_supervisor, saved_topic, topic_data, operation, role):
    user = other_supervisor if role == "OTHER_SUPERVISOR" else actors[role] if role else None
    headers = authorization(user) if user else {}
    path = f"/api/v1/topics/{saved_topic['id']}"
    response = await client.put(path, json={**topic_data, "title": "Unauthorized change"}, headers=headers) if operation == "update" else await client.post(path + "/archive", headers=headers)
    assert response.status_code == (401 if role is None else 403)
    topic = await session.get(Topic, saved_topic["id"])
    assert topic.title == saved_topic["title"] and topic.status == TopicStatus.AVAILABLE


@pytest.mark.asyncio
async def test_topic_update_replaces_associations(client, session, actors, saved_topic, topic_data, catalog_items):
    changed = {**topic_data, "title": "Updated topic", "prerequisites": [{"skill_id": catalog_items["skills"][1], "min_proficiency": 5}], "required_roles": ["FULLSTACK"], "interest_ids": [catalog_items["interests"][1]]}
    headers = authorization(actors[UserRole.SUPERVISOR])
    first = await client.put(f"/api/v1/topics/{saved_topic['id']}", json=changed, headers=headers)
    second = await client.put(f"/api/v1/topics/{saved_topic['id']}", json=changed, headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert first.json()["prerequisites"][0]["name"] == "React"
    assert first.json()["required_roles"] == ["FULLSTACK"]
    assert first.json()["interests"][0]["name"] == "Web Systems"
    for model in (TopicPrerequisite, TopicRole, TopicInterest):
        assert await session.scalar(select(func.count()).select_from(model)) == 1


@pytest.mark.asyncio
async def test_archiving_is_idempotent_and_hides_default_listing(client, actors, saved_topic, topic_data):
    headers = authorization(actors[UserRole.SUPERVISOR])
    path = f"/api/v1/topics/{saved_topic['id']}"
    for _ in range(2):
        response = await client.post(path + "/archive", headers=headers)
        assert response.status_code == 200 and response.json()["status"] == "ARCHIVED"
    assert (await client.get("/api/v1/topics", headers=headers)).json()["total"] == 0
    assert (await client.get("/api/v1/topics?status=ARCHIVED", headers=headers)).json()["total"] == 1
    assert (await client.put(path, json=topic_data, headers=headers)).status_code == 409


@pytest.mark.asyncio
async def test_allocated_topics_cannot_be_edited_or_archived(client, session, actors, saved_topic, topic_data):
    topic = await session.get(Topic, saved_topic["id"])
    topic.status = TopicStatus.ALLOCATED
    await session.commit()
    headers = authorization(actors[UserRole.SUPERVISOR])
    path = f"/api/v1/topics/{saved_topic['id']}"
    assert (await client.put(path, json=topic_data, headers=headers)).status_code == 409
    assert (await client.post(path + "/archive", headers=headers)).status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("level", [0, 6, True, "3", 1.5, None])
async def test_prerequisite_proficiency_validation(client, actors, topic_data, level):
    data = {**topic_data, "prerequisites": [{**topic_data["prerequisites"][0], "min_proficiency": level}]}
    assert (await client.post("/api/v1/topics", json=data, headers=authorization(actors[UserRole.SUPERVISOR]))).status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    {"title": " "}, {"title": "x" * 301}, {"description": ""}, {"expected_deliverables": " "},
    {"description": "Invalid\x00text"}, {"max_team_size": 0}, {"max_team_size": 4}, {"max_team_size": True},
    {"required_roles": ["UNKNOWN"]}, {"required_roles": ["BACKEND", "BACKEND"]},
    {"supervisor_id": 1}, {"status": "ALLOCATED"}, {"interest_ids": [2147483647]},
    {"prerequisites": [{"skill_id": 2147483647, "min_proficiency": 3}]},
])
async def test_topic_payload_validation(client, session, actors, topic_data, changes):
    response = await client.post("/api/v1/topics", json={**topic_data, **changes}, headers=authorization(actors[UserRole.SUPERVISOR]))
    assert response.status_code == 422
    assert await session.scalar(select(Topic.id)) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["prerequisites", "interest_ids"])
async def test_topic_duplicate_associations_are_rejected(client, actors, topic_data, field):
    response = await client.post("/api/v1/topics", json={**topic_data, field: topic_data[field] * 2}, headers=authorization(actors[UserRole.SUPERVISOR]))
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_invalid_update_preserves_existing_topic(client, actors, saved_topic, topic_data):
    headers = authorization(actors[UserRole.SUPERVISOR])
    path = f"/api/v1/topics/{saved_topic['id']}"
    response = await client.put(path, json={**topic_data, "title": "Should not persist", "interest_ids": [2147483647]}, headers=headers)
    assert response.status_code == 422
    assert (await client.get(path, headers=headers)).json() == saved_topic


@pytest.mark.asyncio
async def test_topic_filters_are_combined_and_paginated(client, actors, other_supervisor, saved_topic, topic_data, catalog_items):
    headers = authorization(actors[UserRole.SUPERVISOR])
    second = await client.post("/api/v1/topics", json={**topic_data, "title": "100% full stack", "prerequisites": [*topic_data["prerequisites"], {"skill_id": catalog_items["skills"][1], "min_proficiency": 2}], "interest_ids": catalog_items["interests"]}, headers=headers)
    third = await client.post("/api/v1/topics", json={**topic_data, "title": "Frontend_only", "prerequisites": [{"skill_id": catalog_items["skills"][1], "min_proficiency": 3}], "required_roles": ["FRONTEND"]}, headers=authorization(other_supervisor))
    assert second.status_code == third.status_code == 201
    queries = [
        ({"q": "100%"}, [second.json()["id"]]),
        ({"q": "_"}, [third.json()["id"]]),
        ({"supervisor_id": other_supervisor.id}, [third.json()["id"]]),
        ([("skill_ids", value) for value in catalog_items["skills"]], [second.json()["id"]]),
        ([("interest_ids", value) for value in catalog_items["interests"]], [second.json()["id"]]),
        ({"supervisor_id": saved_topic["supervisor_id"], "q": "full stack", "required_roles": "BACKEND"}, [second.json()["id"]]),
    ]
    for params, ids in queries:
        response = await client.get("/api/v1/topics", params=params, headers=headers)
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["items"]] == ids
    page = (await client.get("/api/v1/topics?limit=1&offset=1", headers=headers)).json()
    assert page["total"] == 3 and page["items"][0]["id"] == second.json()["id"]
    for query in ("limit=101", "skill_ids=0", "status=UNKNOWN", "required_roles=UNKNOWN"):
        assert (await client.get("/api/v1/topics?" + query, headers=headers)).status_code == 422


@pytest.mark.asyncio
async def test_missing_topic_returns_404(client, actors, topic_data):
    headers = authorization(actors[UserRole.SUPERVISOR])
    path = "/api/v1/topics/2147483647"
    assert (await client.get(path, headers=headers)).status_code == 404
    assert (await client.put(path, json=topic_data, headers=headers)).status_code == 404
    assert (await client.post(path + "/archive", headers=headers)).status_code == 404
