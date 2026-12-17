import asyncio
from datetime import timedelta

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.core.security import hash_password, verify_password
from app.models import User
from app.models.enums import UserRole
from app.services.roles import lock_role_management
from tests.test_activation_concurrency import concurrent_activation
from tests.test_import_concurrency import wait_for_import_lock
from tests.test_workflow_concurrency import compete
from tests.test_password_reset import NEW_PASSWORD, OLD_PASSWORD, issue, redeem


@pytest_asyncio.fixture
async def concurrent_reset(concurrent_activation):
    client, headers, sessions, admin_id, user_id = concurrent_activation
    async with sessions() as session:
        (await session.get(User, user_id)).hashed_password = hash_password(OLD_PASSWORD)
        await session.commit()
    yield client, headers, sessions, admin_id, user_id


@pytest.mark.asyncio
async def test_reset_token_concurrent_redemption_once(concurrent_reset):
    client, headers, sessions, admin_id, user_id = concurrent_reset
    token = (await issue(client, headers, user_id)).json()["reset_token"]
    passwords = [NEW_PASSWORD, "OtherRecoveredPassword2026!"]
    responses = await compete(
        sessions,
        select(User).where(User.id == user_id),
        [
            lambda password=password: redeem(client, token, password)
            for password in passwords
        ],
    )
    assert sorted(response.status_code for response in responses) == [204, 400]
    async with sessions() as session:
        user = await session.get(User, user_id)
        assert user.auth_version == 1 and user.password_reset_token_hash is None
        for password, response in zip(passwords, responses):
            assert verify_password(password, user.hashed_password) == (
                response.status_code == 204
            )


@pytest.mark.asyncio
async def test_concurrent_reset_issuance_respects_cooldown(concurrent_reset):
    client, headers, sessions, admin_id, user_id = concurrent_reset
    responses = await asyncio.wait_for(
        asyncio.gather(
            issue(client, headers, user_id), issue(client, headers, user_id)
        ),
        10,
    )
    assert sorted(response.status_code for response in responses) == [200, 429]


@pytest.mark.asyncio
@pytest.mark.parametrize("reissue_first", [True, False])
async def test_reset_reissue_and_redemption_serialize(concurrent_reset, reissue_first):
    client, headers, sessions, admin_id, user_id = concurrent_reset
    token = (await issue(client, headers, user_id)).json()["reset_token"]
    async with sessions() as session:
        (await session.get(User, user_id)).password_reset_issued_at -= timedelta(
            minutes=2
        )
        await session.commit()
    requests = [lambda: issue(client, headers, user_id), lambda: redeem(client, token)]
    if not reissue_first:
        requests.reverse()
    responses = await compete(
        sessions, select(User).where(User.id == user_id), requests, ordered=True
    )
    assert [response.status_code for response in responses] == (
        [200, 400] if reissue_first else [204, 200]
    )
    new_token = responses[0 if reissue_first else 1].json()["reset_token"]
    assert (await redeem(client, new_token)).status_code == 204


@pytest.mark.asyncio
@pytest.mark.parametrize("role_change_first", [True, False])
async def test_reset_and_role_change_serialize(concurrent_reset, role_change_first):
    client, headers, sessions, admin_id, user_id = concurrent_reset
    token = (await issue(client, headers, user_id)).json()["reset_token"]
    requests = [
        lambda: client.patch(
            f"/api/v1/admin/users/{user_id}/role",
            headers=headers,
            json={"role": "SUPERVISOR"},
        ),
        lambda: redeem(client, token),
    ]
    if not role_change_first:
        requests.reverse()
    responses = await compete(
        sessions, select(User).where(User.id == user_id), requests, ordered=True
    )
    assert [response.status_code for response in responses] == (
        [200, 400] if role_change_first else [204, 200]
    )
    async with sessions() as session:
        user = await session.get(User, user_id)
        assert (
            user.role == UserRole.SUPERVISOR and user.password_reset_token_hash is None
        )
        assert user.auth_version == (0 if role_change_first else 1)
        assert verify_password(
            OLD_PASSWORD if role_change_first else NEW_PASSWORD, user.hashed_password
        )


@pytest.mark.asyncio
async def test_revoked_admin_cannot_issue_password_reset_after_wait(concurrent_reset):
    client, headers, sessions, admin_id, user_id = concurrent_reset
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
            assert (await session.get(User, user_id)).password_reset_token_hash is None
    finally:
        if task is not None:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_login_racing_with_reset_cannot_create_a_valid_old_session(
    concurrent_reset, monkeypatch
):
    from app.api import auth

    client, headers, sessions, admin_id, user_id = concurrent_reset
    token = (await issue(client, headers, user_id)).json()["reset_token"]
    async with sessions() as session:
        email = (await session.get(User, user_id)).email
    verified, release = asyncio.Event(), asyncio.Event()
    original = auth.run_in_threadpool

    async def pause_after_verification(function, *arguments):
        result = await original(function, *arguments)
        verified.set()
        await asyncio.wait_for(release.wait(), 10)
        return result

    monkeypatch.setattr(auth, "run_in_threadpool", pause_after_verification)
    task = asyncio.create_task(
        client.post(
            "/api/v1/auth/login", json={"email": email, "password": OLD_PASSWORD}
        )
    )
    try:
        await asyncio.wait_for(verified.wait(), 10)
        assert (await redeem(client, token)).status_code == 204
        release.set()
        response = await asyncio.wait_for(task, 10)
        assert response.status_code == 200
        assert (
            await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {response.json()['access_token']}"},
            )
        ).status_code == 401
    finally:
        release.set()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
