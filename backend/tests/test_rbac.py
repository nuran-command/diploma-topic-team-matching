import asyncio
from typing import Annotated
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import Depends, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.dependencies import DepartmentAdmin, Student, Supervisor, require_roles
from app.core.database import get_session
from app.core.security import create_access_token, verify_password
from app.models import Base, StudentProfile, SupervisorProfile, Topic, User
from app.models.enums import DevelopmentRole, UserRole
from app.schemas.auth import RegisterRequest
from app.services.roles import bootstrap_department_admin, change_user_role

STAFF = {"email": "teacher@astanait.edu.kz", "full_name": "Teacher", "password": "staff-password-123", "role": "SUPERVISOR"}


def authorization(user):
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


@pytest_asyncio.fixture
async def actors(session):
    users = {role: User(email=f"{role.value.lower()}@astanait.edu.kz", full_name=role.value, hashed_password="test-hash", role=role) for role in UserRole}
    session.add_all(users.values())
    await session.flush()
    session.add(SupervisorProfile(user_id=users[UserRole.SUPERVISOR].id))
    await session.flush()
    return users


@pytest_asyncio.fixture
async def guarded_client(session):
    application = FastAPI()

    async def override_session():
        yield session

    application.dependency_overrides[get_session] = override_session

    @application.get("/STUDENT")
    async def student(user: Student):
        return {"id": user.id}

    @application.get("/SUPERVISOR")
    async def supervisor(user: Supervisor):
        return {"id": user.id}

    @application.get("/DEPARTMENT_ADMIN")
    async def administrator(user: DepartmentAdmin):
        return {"id": user.id}

    @application.get("/shared")
    async def shared(user: Annotated[User, Depends(require_roles(UserRole.STUDENT, UserRole.SUPERVISOR))]):
        return {"id": user.id}

    async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as value:
        yield value


@pytest.mark.asyncio
@pytest.mark.parametrize("required", list(UserRole))
async def test_role_guards_require_authentication(guarded_client, required):
    response = await guarded_client.get(f"/{required.value}")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
@pytest.mark.parametrize("required", list(UserRole))
@pytest.mark.parametrize("actual", list(UserRole))
async def test_role_access_matrix(guarded_client, actors, required, actual):
    response = await guarded_client.get(f"/{required.value}", headers=authorization(actors[actual]))
    assert response.status_code == (200 if required == actual else 403)


@pytest.mark.asyncio
@pytest.mark.parametrize("role", list(UserRole))
async def test_explicit_shared_role_access(guarded_client, actors, role):
    response = await guarded_client.get("/shared", headers=authorization(actors[role]))
    assert response.status_code == (403 if role == UserRole.DEPARTMENT_ADMIN else 200)


def test_empty_role_guard_is_rejected():
    with pytest.raises(ValueError):
        require_roles()


@pytest.mark.asyncio
@pytest.mark.parametrize("role,status", [(None, 401), (UserRole.STUDENT, 403), (UserRole.SUPERVISOR, 403), (UserRole.DEPARTMENT_ADMIN, 201)])
async def test_staff_creation_access(client, session, actors, role, status):
    response = await client.post("/api/v1/admin/users", json=STAFF, headers=authorization(actors[role]) if role else {})
    assert response.status_code == status
    if status == 201:
        user = await session.get(User, response.json()["id"])
        assert verify_password(STAFF["password"], user.hashed_password)
        assert "hashed_password" not in response.json()
        assert (await session.get(SupervisorProfile, user.id)).max_teams == 0
    else:
        assert await session.scalar(select(User.id).where(User.email == STAFF["email"])) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("role,status", [(None, 401), (UserRole.STUDENT, 403), (UserRole.SUPERVISOR, 403), (UserRole.DEPARTMENT_ADMIN, 200)])
async def test_role_assignment_access(client, session, actors, role, status):
    target = actors[UserRole.STUDENT]
    response = await client.patch(f"/api/v1/admin/users/{target.id}/role", json={"role": "SUPERVISOR"}, headers=authorization(actors[role]) if role else {})
    assert response.status_code == status
    await session.refresh(target)
    assert target.role == (UserRole.SUPERVISOR if status == 200 else UserRole.STUDENT)


@pytest.mark.asyncio
async def test_admin_creates_another_administrator(client, session, actors):
    response = await client.post("/api/v1/admin/users", json={**STAFF, "role": "DEPARTMENT_ADMIN"}, headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 201
    assert response.json()["role"] == "DEPARTMENT_ADMIN"
    assert await session.get(SupervisorProfile, response.json()["id"]) is None
    login = await client.post("/api/v1/auth/login", json={"email": STAFF["email"], "password": STAFF["password"]})
    assert login.status_code == 200


@pytest.mark.asyncio
async def test_duplicate_staff_email_returns_conflict(client, actors):
    headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    assert (await client.post("/api/v1/admin/users", json=STAFF, headers=headers)).status_code == 201
    response = await client.post("/api/v1/admin/users", json={**STAFF, "email": STAFF["email"].upper()}, headers=headers)
    assert response.status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["ADMIN", "STUDENT", "UNKNOWN"])
async def test_staff_creation_rejects_invalid_role(client, actors, role):
    response = await client.post("/api/v1/admin/users", json={**STAFF, "role": role}, headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_last_admin_cannot_be_demoted(client, session, actors):
    admin = actors[UserRole.DEPARTMENT_ADMIN]
    response = await client.patch(f"/api/v1/admin/users/{admin.id}/role", json={"role": "SUPERVISOR"}, headers=authorization(admin))
    assert response.status_code == 409
    await session.refresh(admin)
    assert admin.role == UserRole.DEPARTMENT_ADMIN


@pytest.mark.asyncio
async def test_self_role_change_requires_another_admin(client, session, actors):
    session.add(User(email="other-admin@astanait.edu.kz", full_name="Other admin", hashed_password="hash", role=UserRole.DEPARTMENT_ADMIN))
    await session.flush()
    admin = actors[UserRole.DEPARTMENT_ADMIN]
    response = await client.patch(f"/api/v1/admin/users/{admin.id}/role", json={"role": "STUDENT"}, headers=authorization(admin))
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_noop_self_assignment_is_allowed(client, actors):
    admin = actors[UserRole.DEPARTMENT_ADMIN]
    response = await client.patch(f"/api/v1/admin/users/{admin.id}/role", json={"role": "DEPARTMENT_ADMIN"}, headers=authorization(admin))
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_role_revocation_applies_to_existing_token(client, guarded_client, session, actors):
    supervisor = actors[UserRole.SUPERVISOR]
    token = authorization(supervisor)
    assert (await guarded_client.get("/SUPERVISOR", headers=token)).status_code == 200
    response = await client.patch(f"/api/v1/admin/users/{supervisor.id}/role", json={"role": "STUDENT"}, headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 200
    assert await session.get(SupervisorProfile, supervisor.id) is None
    assert (await guarded_client.get("/SUPERVISOR", headers=token)).status_code == 403
    assert (await guarded_client.get("/STUDENT", headers=token)).status_code == 200


@pytest.mark.asyncio
async def test_role_change_preserves_existing_domain_records(client, session, actors):
    student = actors[UserRole.STUDENT]
    session.add(StudentProfile(user_id=student.id, student_id="SE-2402", primary_role=DevelopmentRole.BACKEND))
    supervisor = actors[UserRole.SUPERVISOR]
    topic = Topic(supervisor_id=supervisor.id, title="Existing topic", description="Test", expected_deliverables="Test")
    session.add(topic)
    await session.flush()
    headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    for target in (student, supervisor):
        response = await client.patch(f"/api/v1/admin/users/{target.id}/role", json={"role": "DEPARTMENT_ADMIN"}, headers=headers)
        assert response.status_code == 409
    assert (await session.get(Topic, topic.id)).supervisor_id == supervisor.id


@pytest.mark.asyncio
async def test_missing_user_returns_404(client, actors):
    response = await client.patch("/api/v1/admin/users/2147483647/role", json={"role": "SUPERVISOR"}, headers=authorization(actors[UserRole.DEPARTMENT_ADMIN]))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_bootstrap_creates_only_the_first_admin(session):
    data = RegisterRequest(**{key: value for key, value in STAFF.items() if key != "role"})
    admin = await bootstrap_department_admin(session, data)
    assert admin.role == UserRole.DEPARTMENT_ADMIN
    original_hash = admin.hashed_password
    assert verify_password(data.password, original_hash)
    with pytest.raises(HTTPException) as error:
        await bootstrap_department_admin(session, data)
    assert error.value.status_code == 409
    assert admin.hashed_password == original_hash


@pytest.mark.asyncio
async def test_bootstrap_does_not_promote_existing_student(session):
    user = User(email=STAFF["email"], full_name="Student", hashed_password="existing-hash", role=UserRole.STUDENT)
    session.add(user)
    await session.flush()
    data = RegisterRequest(**{key: value for key, value in STAFF.items() if key != "role"})
    with pytest.raises(HTTPException) as error:
        await bootstrap_department_admin(session, data)
    assert error.value.status_code == 409
    assert user.role == UserRole.STUDENT and user.hashed_password == "existing-hash"


@pytest_asyncio.fixture
async def isolated_sessions(database_url):
    schema = f"rbac_test_{uuid4().hex}"
    engine = create_async_engine(database_url, poolclass=NullPool, connect_args={"server_settings": {"search_path": schema}}, hide_parameters=True)
    created = False
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            await connection.run_sync(Base.metadata.create_all)
        created = True
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        try:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_bootstrap_creates_one_admin(isolated_sessions):
    async def create(email):
        async with isolated_sessions() as session:
            try:
                await bootstrap_department_admin(session, RegisterRequest(email=email, full_name="First admin", password=STAFF["password"]))
                return 201
            except HTTPException as exception:
                return exception.status_code

    statuses = await asyncio.gather(create("first-one@astanait.edu.kz"), create("first-two@astanait.edu.kz"))
    assert sorted(statuses) == [201, 409]
    async with isolated_sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User).where(User.role == UserRole.DEPARTMENT_ADMIN)) == 1


@pytest.mark.asyncio
async def test_concurrent_admin_revocation_rechecks_actor(isolated_sessions):
    async with isolated_sessions() as session:
        users = [User(email=f"admin-{index}@astanait.edu.kz", full_name="Admin", hashed_password="test-hash", role=UserRole.DEPARTMENT_ADMIN) for index in range(2)]
        session.add_all(users)
        await session.commit()
        first, second = [user.id for user in users]

    async def demote(actor, target):
        async with isolated_sessions() as session:
            try:
                await change_user_role(session, actor, target, UserRole.STUDENT)
                return 200
            except HTTPException as exception:
                return exception.status_code

    assert sorted(await asyncio.gather(demote(first, second), demote(second, first))) == [200, 403]
    async with isolated_sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User).where(User.role == UserRole.DEPARTMENT_ADMIN)) == 1
