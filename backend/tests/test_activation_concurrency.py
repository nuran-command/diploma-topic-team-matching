import asyncio

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.security import PENDING_ACTIVATION_PASSWORD, verify_password
from app.models import User
from app.models.enums import UserRole
from app.services.roles import lock_role_management
from tests.helpers import authorization
from tests.test_activation import PASSWORD, activate, issue
from tests.test_import_concurrency import wait_for_import_lock
from tests.test_workflow_concurrency import compete


@pytest_asyncio.fixture
async def concurrent_activation(isolated_sessions):
    from app.core.database import get_session
    from app.main import app

    async with isolated_sessions() as session:
        admin = User(email="admin@astanait.edu.kz", full_name="Admin", role=UserRole.DEPARTMENT_ADMIN, hashed_password="hash")
        user = User(email="pending@astanait.edu.kz", full_name="Pending", role=UserRole.STUDENT, hashed_password=PENDING_ACTIVATION_PASSWORD)
        session.add_all([admin, user])
        await session.commit()
        headers, admin_id, user_id = authorization(admin), admin.id, user.id

    async def independent_session():
        async with isolated_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = independent_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, headers, isolated_sessions, admin_id, user_id
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.mark.asyncio
async def test_concurrent_activation_consumes_token_once(concurrent_activation):
    client, headers, sessions, admin_id, user_id = concurrent_activation
    token = (await issue(client, headers, user_id)).json()["activation_token"]
    passwords = [PASSWORD, "DifferentOwnerPassword2026!"]
    responses = await compete(sessions, select(User).where(User.id == user_id), [lambda password=password: activate(client, token, password) for password in passwords])
    assert sorted(response.status_code for response in responses) == [204, 400]
    async with sessions() as session:
        user = await session.get(User, user_id)
        assert user.activation_token_hash is None and user.activation_expires_at is None
        for password, response in zip(passwords, responses):
            assert verify_password(password, user.hashed_password) == (response.status_code == 204)


@pytest.mark.asyncio
@pytest.mark.parametrize("reissue_first", [True, False])
async def test_reissue_and_activation_serialize(concurrent_activation, reissue_first):
    client, headers, sessions, admin_id, user_id = concurrent_activation
    token = (await issue(client, headers, user_id)).json()["activation_token"]
    requests = [lambda: issue(client, headers, user_id), lambda: activate(client, token)]
    if not reissue_first:
        requests.reverse()
    responses = await compete(sessions, select(User).where(User.id == user_id), requests, ordered=True)
    assert [response.status_code for response in responses] == ([200, 400] if reissue_first else [204, 409])
    if reissue_first:
        assert (await activate(client, responses[0].json()["activation_token"])).status_code == 204


@pytest.mark.asyncio
async def test_revoked_admin_cannot_issue_after_waiting(concurrent_activation):
    client, headers, sessions, admin_id, user_id = concurrent_activation
    task = None
    try:
        async with sessions() as coordinator:
            await lock_role_management(coordinator)
            (await coordinator.get(User, admin_id)).role = UserRole.STUDENT
            await coordinator.flush()
            task = asyncio.create_task(issue(client, headers, user_id))
            await wait_for_import_lock(sessions, "%pg_advisory_xact_lock%")
            await coordinator.commit()
        assert (await asyncio.wait_for(task, 10)).status_code == 403
        async with sessions() as session:
            user = await session.get(User, user_id)
            assert user.activation_token_hash is None and user.hashed_password == PENDING_ACTIVATION_PASSWORD
    finally:
        if task is not None:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
