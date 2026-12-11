import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.models import Interest, SupervisorInterest, SupervisorProfile, Topic, User
from app.models.enums import TopicStatus, UserRole
from tests.helpers import authorization


@pytest_asyncio.fixture
async def supervisor_data(session, actors, catalog_items):
    owner = actors[UserRole.SUPERVISOR]
    quota = await session.get(SupervisorProfile, owner.id)
    quota.max_teams = 2
    other = User(email="public-supervisor@astanait.edu.kz", full_name="Dias Researcher", role=UserRole.SUPERVISOR, hashed_password="hash")
    session.add(other)
    await session.flush()
    session.add(SupervisorProfile(user_id=other.id, max_teams=0, department="Data Science", bio="Existing biography"))
    topics = [Topic(supervisor_id=owner.id, title=f"Owner topic {index}", description="Description", expected_deliverables="Results", status=status) for index, status in enumerate((TopicStatus.AVAILABLE, TopicStatus.ARCHIVED, TopicStatus.ALLOCATED))]
    topics.append(Topic(supervisor_id=other.id, title="Other topic", description="Description", expected_deliverables="Results"))
    session.add_all(topics)
    await session.commit()
    return {"owner_id": owner.id, "other_id": other.id, "owner_headers": authorization(owner), "other_headers": authorization(other), "admin_headers": authorization(actors[UserRole.DEPARTMENT_ADMIN]), "student_headers": authorization(actors[UserRole.STUDENT]), "skills": catalog_items["skills"], "interests": catalog_items["interests"]}


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, *UserRole])
@pytest.mark.parametrize("detail", [False, True])
async def test_public_supervisor_access(client, actors, supervisor_data, role, detail):
    path = f"/api/v1/supervisors/{supervisor_data['owner_id']}" if detail else "/api/v1/supervisors"
    response = await client.get(path, headers=authorization(actors[role]) if role else {})
    assert response.status_code == (401 if role is None else 200)


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, *UserRole])
@pytest.mark.parametrize("method", ["GET", "PUT"])
async def test_own_supervisor_profile_access(client, actors, role, method):
    response = await client.request(method, "/api/v1/supervisors/me", json={} if method == "PUT" else None, headers=authorization(actors[role]) if role else {})
    assert response.status_code == (401 if role is None else 200 if role == UserRole.SUPERVISOR else 403)


@pytest.mark.asyncio
async def test_profile_round_trip_and_student_topic_choice(client, session, supervisor_data):
    data = supervisor_data
    response = await client.put("/api/v1/supervisors/me", json={"department": " Software Engineering ", "bio": " Research in accessible web systems. ", "interest_ids": data["interests"]}, headers=data["owner_headers"])
    assert response.status_code == 200
    profile = response.json()
    assert profile["department"] == "Software Engineering" and profile["bio"] == "Research in accessible web systems."
    assert {item["id"] for item in profile["interests"]} == set(data["interests"])
    assert profile["available_topics"] == 1
    assert profile["max_teams"] == profile["remaining_teams"] == 2 and profile["approved_teams"] == 0
    assert not {"email", "hashed_password", "pending_applications", "role"} & profile.keys()
    public = await client.get(f"/api/v1/supervisors/{data['owner_id']}", headers=data["student_headers"])
    assert public.json() == profile
    topics = await client.get(f"/api/v1/topics?supervisor_id={data['owner_id']}", headers=data["student_headers"])
    assert topics.json()["total"] == 1
    assert all(item["supervisor_id"] == profile["supervisor_id"] for item in topics.json()["items"])
    assert (await session.get(SupervisorProfile, data["other_id"])).bio == "Existing biography"


@pytest.mark.asyncio
async def test_profile_replacement_and_empty_fields(client, supervisor_data):
    headers = supervisor_data["owner_headers"]
    await client.put("/api/v1/supervisors/me", json={"bio": "Research", "department": "School", "interest_ids": supervisor_data["interests"]}, headers=headers)
    response = await client.put("/api/v1/supervisors/me", json={"bio": " ", "department": " "}, headers=headers)
    assert response.status_code == 200
    assert response.json()["bio"] is None and response.json()["department"] is None and response.json()["interests"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [{"max_teams": 10}, {"supervisor_id": 1}, {"user_id": 1}, {"role": "DEPARTMENT_ADMIN"}, {"email": "other@astanait.edu.kz"}, {"bio": "x" * 5001}, {"department": "x" * 201}, {"bio": "Bad\x00text"}])
async def test_supervisor_profile_rejects_privileged_or_invalid_fields(client, supervisor_data, changes):
    response = await client.put("/api/v1/supervisors/me", json=changes, headers=supervisor_data["owner_headers"])
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_interest_validation_preserves_existing_profile(client, supervisor_data):
    data = supervisor_data
    original = {"department": "SE", "bio": "Keep this", "interest_ids": data["interests"]}
    assert (await client.put("/api/v1/supervisors/me", json=original, headers=data["owner_headers"])).status_code == 200
    for interests in ([data["interests"][0], data["interests"][0]], [2147483647], [True], [0]):
        response = await client.put("/api/v1/supervisors/me", json={"bio": "Invalid edit", "interest_ids": interests}, headers=data["owner_headers"])
        assert response.status_code == 422
    response = await client.get("/api/v1/supervisors/me", headers=data["owner_headers"])
    assert response.json()["bio"] == original["bio"]
    assert len(response.json()["interests"]) == 2


@pytest.mark.asyncio
async def test_directory_filters_and_pagination(client, supervisor_data):
    data = supervisor_data
    await client.put("/api/v1/supervisors/me", json={"department": "Software Engineering", "interest_ids": data["interests"]}, headers=data["owner_headers"])
    await client.put("/api/v1/supervisors/me", json={"department": "Data Science", "interest_ids": data["interests"][:1]}, headers=data["other_headers"])
    queries = {"q=software&has_capacity=true": [data["owner_id"]], "q=researcher&has_capacity=false": [data["other_id"]], "q=%25": [], "has_capacity=true": [data["owner_id"]], "has_capacity=false": [data["other_id"]], f"interest_ids={data['interests'][0]}&interest_ids={data['interests'][1]}": [data["owner_id"]]}
    for query, expected in queries.items():
        response = await client.get("/api/v1/supervisors?" + query, headers=data["student_headers"])
        assert response.status_code == 200
        assert [item["supervisor_id"] for item in response.json()["items"]] == expected
    response = await client.get("/api/v1/supervisors?limit=1&offset=1", headers=data["student_headers"])
    assert response.json()["total"] == 2 and response.json()["items"][0]["supervisor_id"] == data["other_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "interest_ids=0", "has_capacity=unknown"])
async def test_supervisor_filter_validation(client, supervisor_data, query):
    assert (await client.get("/api/v1/supervisors?" + query, headers=supervisor_data["student_headers"])).status_code == 422


@pytest.mark.asyncio
async def test_missing_and_non_supervisor_accounts(client, actors, supervisor_data):
    headers = supervisor_data["student_headers"]
    for user_id in (2147483647, actors[UserRole.STUDENT].id):
        assert (await client.get(f"/api/v1/supervisors/{user_id}", headers=headers)).status_code == 404


@pytest.mark.asyncio
async def test_supervisor_interest_prevents_catalog_deletion(client, supervisor_data):
    data = supervisor_data
    await client.put("/api/v1/supervisors/me", json={"interest_ids": data["interests"]}, headers=data["owner_headers"])
    response = await client.delete(f"/api/v1/interests/{data['interests'][0]}", headers=data["admin_headers"])
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_role_change_removes_only_supervisor_associations(client, session, actors, catalog_items):
    supervisor_id = actors[UserRole.SUPERVISOR].id
    headers = authorization(actors[UserRole.SUPERVISOR])
    admin_headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    assert (await client.put("/api/v1/supervisors/me", json={"bio": "Research", "interest_ids": catalog_items["interests"]}, headers=headers)).status_code == 200
    response = await client.patch(f"/api/v1/admin/users/{supervisor_id}/role", json={"role": "STUDENT"}, headers=admin_headers)
    assert response.status_code == 200
    assert await session.get(SupervisorProfile, supervisor_id) is None
    assert await session.scalar(select(func.count()).select_from(SupervisorInterest).where(SupervisorInterest.supervisor_id == supervisor_id)) == 0
    assert await session.scalar(select(func.count()).select_from(Interest)) == 2
    assert (await client.get(f"/api/v1/supervisors/{supervisor_id}", headers=admin_headers)).status_code == 404
    assert (await client.put("/api/v1/supervisors/me", json={}, headers=headers)).status_code == 403
