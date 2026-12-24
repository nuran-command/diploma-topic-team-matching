import asyncio
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.api import entra
from app.core.database import get_session
from app.core.security import PENDING_ACTIVATION_PASSWORD, hash_password
from app.main import app
from app.models import User
from app.models.enums import UserRole
from app.services.roles import lock_role_management
from tests.helpers import authorization
from tests.test_activation import activate, issue as issue_activation
from tests.test_entra import configured
from tests.test_import_concurrency import wait_for_import_lock
from tests.test_password_reset import issue as issue_reset, redeem
from tests.workflow_helpers import accept, create, invite, submit, workflow_cohort

ADMIN = "/api/v1/admin/users"
AUTH = "/api/v1/auth"
PASSWORD = "OriginalPassword2026!"


async def deactivate(client, headers, user_id):
    return await client.post(f"{ADMIN}/{user_id}/deactivate", headers=headers)


@pytest.mark.asyncio
async def test_deactivation_revokes_password_login_and_jwt_and_is_idempotent(
    client, session, actors
):
    user = actors[UserRole.STUDENT]
    original_hash = hash_password(PASSWORD)
    user.hashed_password = original_hash
    await session.commit()
    admin = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    credentials = {"email": user.email, "password": PASSWORD}
    login = await client.post(f"{AUTH}/login", json=credentials)
    assert login.status_code == 200
    old_jwt = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert (await client.get(f"{AUTH}/me", headers=old_jwt)).status_code == 200

    result = await deactivate(client, admin, user.id)
    assert result.status_code == 200 and result.json()["user_id"] == user.id
    assert result.json()["deactivated_at"]
    assert user.auth_version == 1 and user.hashed_password == original_hash
    assert user.role == UserRole.STUDENT
    assert (await deactivate(client, admin, user.id)).json() == result.json()
    assert user.auth_version == 1

    for headers in (old_jwt, authorization(user)):
        denied = await client.get(f"{AUTH}/me", headers=headers)
        assert (
            denied.status_code == 401 and denied.headers["WWW-Authenticate"] == "Bearer"
        )
    blocked = await client.post(f"{AUTH}/login", json=credentials)
    unknown = await client.post(
        f"{AUTH}/login", json={**credentials, "email": "missing@astanait.edu.kz"}
    )
    assert blocked.status_code == unknown.status_code == 401
    assert blocked.json() == unknown.json()
    assert (await client.get(f"{AUTH}/me", headers=admin)).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, UserRole.STUDENT, UserRole.SUPERVISOR])
async def test_only_department_admin_can_deactivate(client, actors, role):
    user = actors[UserRole.STUDENT]
    headers = authorization(actors[role]) if role else {}
    result = await deactivate(client, headers, user.id)
    assert result.status_code == (401 if role is None else 403)
    assert user.deactivated_at is None


@pytest.mark.asyncio
async def test_deactivation_rejects_self_and_invalid_or_missing_account(client, actors):
    admin = actors[UserRole.DEPARTMENT_ADMIN]
    headers = authorization(admin)
    assert (await deactivate(client, headers, admin.id)).status_code == 409
    assert (await deactivate(client, headers, 0)).status_code == 422
    assert (await deactivate(client, headers, 2147483647)).status_code == 404
    assert (await client.get(f"{AUTH}/me", headers=headers)).status_code == 200


@pytest.mark.asyncio
async def test_deactivation_clears_setup_tokens_and_rejects_reissue(
    client, session, actors
):
    admin = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    user = actors[UserRole.STUDENT]
    pending = User(
        email="pending-deactivation@astanait.edu.kz",
        full_name="Pending student",
        hashed_password=PENDING_ACTIVATION_PASSWORD,
        role=UserRole.STUDENT,
    )
    session.add(pending)
    await session.commit()
    active_id, pending_id = user.id, pending.id

    reset_token = (await issue_reset(client, admin, active_id)).json()["reset_token"]
    activation_token = (await issue_activation(client, admin, pending_id)).json()[
        "activation_token"
    ]
    for user_id in (active_id, pending_id):
        assert (await deactivate(client, admin, user_id)).status_code == 200
    assert (
        user.password_reset_token_hash is None
        and user.password_reset_expires_at is None
    )
    assert (
        pending.activation_token_hash is None and pending.activation_expires_at is None
    )
    assert (await redeem(client, reset_token)).status_code == 400
    assert (await activate(client, activation_token)).status_code == 400
    assert (await issue_reset(client, admin, active_id)).status_code == 409
    assert (await issue_activation(client, admin, pending_id)).status_code == 409


@pytest.mark.asyncio
async def test_deactivation_blocks_entra_exchange_and_link(
    client, session, actors, configured, monkeypatch
):
    linked = actors[UserRole.SUPERVISOR]
    unlinked = actors[UserRole.STUDENT]
    tenant, _ = configured
    identity = f"{tenant}:{uuid4()}"
    linked.entra_identity = identity
    unlinked.hashed_password = hash_password(PASSWORD)
    await session.commit()

    async def provider(code, transaction):
        return identity, "Microsoft account"

    monkeypatch.setattr(entra, "microsoft_identity", provider)

    async def exchange():
        start = (await client.post(f"{AUTH}/entra/start")).json()
        state = parse_qs(urlsplit(start["url"]).query)["state"][0]
        return await client.post(
            f"{AUTH}/entra/exchange",
            json={
                "code": "sample-code",
                "state": state,
                "transaction": start["transaction"],
            },
        )

    before = await exchange()
    assert before.status_code == 200
    old_jwt = {"Authorization": f"Bearer {before.json()['access_token']}"}
    admin = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    assert (await deactivate(client, admin, linked.id)).status_code == 200
    denied = await exchange()
    assert denied.status_code == 401 and "access_token" not in denied.json()
    assert linked.entra_identity == identity
    assert (await client.get(f"{AUTH}/me", headers=old_jwt)).status_code == 401

    proof = entra.issue("link", identity=f"{tenant}:{uuid4()}")
    assert (await deactivate(client, admin, unlinked.id)).status_code == 200
    denied = await client.post(
        f"{AUTH}/entra/link",
        json={"email": unlinked.email, "password": PASSWORD, "proof": proof},
    )
    assert denied.status_code == 401 and unlinked.entra_identity is None


@pytest.mark.asyncio
async def test_deactivation_preserves_approved_team_and_application_history(
    client, session, actors
):
    data = await workflow_cohort(session)
    team_id = await create(client, data)
    invitation = await invite(client, data, team_id)
    await accept(client, data, invitation)
    application_id = await submit(client, data, team_id)
    application = f"/api/v1/applications/{application_id}"
    team = f"/api/v1/teams/{team_id}"
    student = data["headers"][0]
    supervisor = data["supervisor_headers"][0]
    admin = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    assert (
        await client.post(f"{application}/approve", headers=supervisor, json={})
    ).status_code == 200

    history = {}
    for path, headers in (
        (team, student),
        (application, student),
        (f"{application}/snapshot", student),
        (f"/api/v1/admin/supervisors/{data['supervisors'][0]}/quota", admin),
    ):
        result = await client.get(path, headers=headers)
        assert result.status_code == 200
        history[path] = (headers, result.json())

    assert (await deactivate(client, admin, data["students"][1])).status_code == 200
    assert (await deactivate(client, admin, data["supervisors"][0])).status_code == 200
    assert (await client.get(team, headers=data["headers"][1])).status_code == 401
    assert (await client.get(application, headers=supervisor)).status_code == 401
    for path, (headers, original) in history.items():
        response = await client.get(path, headers=headers)
        assert response.status_code == 200 and response.json() == original


@pytest.mark.asyncio
async def test_deactivation_rolls_back_revocation_and_token_cleanup(
    client, session, actors, monkeypatch
):
    user = actors[UserRole.STUDENT]
    user_id = user.id
    headers = authorization(user)
    admin = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    assert (await issue_reset(client, admin, user_id)).status_code == 200
    token_hash = user.password_reset_token_hash
    original_flush = session.flush

    async def fail_flush(*args, **kwargs):
        await original_flush(*args, **kwargs)
        raise OperationalError("deactivate", {}, Exception("simulated failure"))

    monkeypatch.setattr(session, "flush", fail_flush)
    assert (await deactivate(client, admin, user_id)).status_code == 503
    monkeypatch.setattr(session, "flush", original_flush)
    user = await session.get(User, user_id)
    assert user.deactivated_at is None and user.auth_version == 0
    assert user.password_reset_token_hash == token_hash
    assert (await client.get(f"{AUTH}/me", headers=headers)).status_code == 200


@pytest.mark.asyncio
async def test_two_admins_cannot_deactivate_each_other(isolated_sessions):
    async with isolated_sessions() as session:
        admins = [
            User(
                email=f"deactivate-admin-{index}@astanait.edu.kz",
                full_name="Admin",
                hashed_password="hash",
                role=UserRole.DEPARTMENT_ADMIN,
            )
            for index in range(2)
        ]
        session.add_all(admins)
        await session.commit()
        ids = [user.id for user in admins]
        headers = [authorization(user) for user in admins]

    async def independent_session():
        async with isolated_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = independent_session
    tasks = []
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            async with isolated_sessions() as coordinator:
                await lock_role_management(coordinator)
                tasks = [
                    asyncio.create_task(deactivate(client, headers[0], ids[1])),
                    asyncio.create_task(deactivate(client, headers[1], ids[0])),
                ]
                await wait_for_import_lock(
                    isolated_sessions, "%pg_advisory_xact_lock%", count=2
                )
                await coordinator.commit()
            responses = await asyncio.wait_for(asyncio.gather(*tasks), 10)
            assert sorted(response.status_code for response in responses) == [200, 403]
            winner = responses[0].status_code == 200
            active = 0 if winner else 1
            assert (
                await client.get(f"{AUTH}/me", headers=headers[active])
            ).status_code == 200
            assert (
                await client.get(f"{AUTH}/me", headers=headers[1 - active])
            ).status_code == 401
        async with isolated_sessions() as session:
            count = await session.scalar(
                select(func.count())
                .select_from(User)
                .where(
                    User.role == UserRole.DEPARTMENT_ADMIN,
                    User.deactivated_at.is_(None),
                )
            )
            assert count == 1
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        app.dependency_overrides.pop(get_session, None)
