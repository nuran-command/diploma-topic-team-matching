import asyncio
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from app.api import auth, entra
from app.core.config import settings
from app.core.database import get_session
from app.main import app
from app.models.entities import AuthRateLimit
from app.models.enums import UserRole
from app.services import auth_rate_limits
from tests.helpers import authorization
from tests.test_entra import configured

AUTH = "/api/v1/auth"
PASSWORD = "correct-password"


def credentials(email="student@astanait.edu.kz"):
    return {"email": email, "password": PASSWORD}


def assert_limited(response):
    assert response.status_code == 429
    assert response.json() == {"detail": "Too many authentication requests"}
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.asyncio
async def test_login_peer_limit_counts_unknown_accounts_and_ignores_forwarded_headers(
    client, monkeypatch
):
    monkeypatch.setitem(auth_rate_limits.CLIENT_LIMITS, "login", 2)
    calls = []

    def verify(password, password_hash):
        calls.append(password)
        return False

    monkeypatch.setattr(auth, "verify_password", verify)
    for index in range(3):
        response = await client.post(
            f"{AUTH}/login",
            json=credentials(f"unknown{index}@astanait.edu.kz"),
            headers={
                "X-Forwarded-For": f"192.0.2.{index + 1}",
                "X-Real-IP": f"192.0.2.{index + 1}",
            },
        )
        if index < 2:
            assert response.status_code == 401
        else:
            assert_limited(response)
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_login_and_entra_link_share_normalized_email_budget_across_peers(
    client, session, monkeypatch, configured
):
    monkeypatch.setattr(auth_rate_limits, "PASSWORD_ACCOUNT_LIMIT", 1)
    monkeypatch.setattr(auth, "verify_password", lambda *_: False)
    response = await client.post(
        f"{AUTH}/login", json=credentials("Student@astanait.edu.kz")
    )
    assert response.status_code == 401
    proof = entra.issue("link", identity=f"{settings.ENTRA_TENANT_ID}:{uuid4()}")
    transport = ASGITransport(app=app, client=("192.0.2.50", 1234))
    async with AsyncClient(transport=transport, base_url="http://test") as another_peer:
        response = await another_peer.post(
            f"{AUTH}/entra/link", json={**credentials(), "proof": proof}
        )
        assert_limited(response)
        response = await another_peer.post(
            f"{AUTH}/login", json=credentials("other@astanait.edu.kz")
        )
        assert response.status_code == 401

    keys = (await session.scalars(select(AuthRateLimit.key))).all()
    assert keys
    assert all(
        len(key) == 64 and "student" not in key and "192.0.2" not in key for key in keys
    )


@pytest.mark.asyncio
async def test_expiry_allows_login_again_and_cleans_old_counters(
    client, session, actors, monkeypatch
):
    monkeypatch.setitem(auth_rate_limits.CLIENT_LIMITS, "login", 1)
    monkeypatch.setattr(auth, "verify_password", lambda *_: True)
    assert (await client.post(f"{AUTH}/login", json=credentials())).status_code == 200
    assert_limited(await client.post(f"{AUTH}/login", json=credentials()))

    now = datetime.now(timezone.utc)
    await session.execute(
        update(AuthRateLimit).values(expires_at=now - timedelta(seconds=2))
    )
    session.add(
        AuthRateLimit(key="a" * 64, attempts=3, expires_at=now - timedelta(minutes=5))
    )
    await session.commit()
    assert (await client.post(f"{AUTH}/login", json=credentials())).status_code == 200
    assert await session.get(AuthRateLimit, "a" * 64) is None


@pytest.mark.asyncio
async def test_reset_budget_survives_rejected_token_without_consuming_valid_token(
    client, session, actors, monkeypatch
):
    monkeypatch.setitem(auth_rate_limits.CLIENT_LIMITS, "reset_password", 1)
    admin = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    user = actors[UserRole.STUDENT]
    issued = await client.post(
        f"/api/v1/admin/users/{user.id}/password-reset",
        headers=admin,
        json={"identity_confirmed": True},
    )
    assert issued.status_code == 200
    invalid = {"token": "X" * 43, "password": PASSWORD}
    valid = {"token": issued.json()["reset_token"], "password": PASSWORD}
    assert (
        await client.post(f"{AUTH}/reset-password", json=invalid)
    ).status_code == 400
    assert_limited(await client.post(f"{AUTH}/reset-password", json=valid))
    monkeypatch.setattr(auth, "verify_password", lambda *_: False)
    assert (await client.post(f"{AUTH}/login", json=credentials())).status_code == 401

    expired = datetime.now(timezone.utc) - timedelta(seconds=2)
    await session.execute(update(AuthRateLimit).values(expires_at=expired))
    await session.commit()
    assert (await client.post(f"{AUTH}/reset-password", json=valid)).status_code == 204


@pytest.mark.asyncio
async def test_admin_reset_budget_covers_multiple_targets(client, actors, monkeypatch):
    monkeypatch.setitem(auth_rate_limits.CLIENT_LIMITS, "issue_reset", 1)
    headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    target = actors[UserRole.STUDENT].id
    payload = {"identity_confirmed": True}
    assert (
        await client.post(
            f"/api/v1/admin/users/{target}/password-reset",
            headers=headers,
            json=payload,
        )
    ).status_code == 200

    target = actors[UserRole.SUPERVISOR].id
    assert_limited(
        await client.post(
            f"/api/v1/admin/users/{target}/password-reset",
            headers=headers,
            json=payload,
        )
    )


@pytest.mark.asyncio
async def test_entra_limits_all_three_stages_before_provider_or_password_work(
    client, configured, monkeypatch
):
    for action in ("entra_start", "entra_exchange", "entra_link"):
        monkeypatch.setitem(auth_rate_limits.CLIENT_LIMITS, action, 1)
    calls = {"provider": 0, "password": 0}

    async def provider(code, transaction):
        calls["provider"] += 1
        return f"{settings.ENTRA_TENANT_ID}:{uuid4()}", "test owner"

    def verify(*_):
        calls["password"] += 1
        return False

    monkeypatch.setattr(entra, "microsoft_identity", provider)
    monkeypatch.setattr(entra, "verify_password", verify)
    start = await client.post(f"{AUTH}/entra/start")
    assert start.status_code == 200
    assert_limited(await client.post(f"{AUTH}/entra/start"))

    tx = start.json()
    state = parse_qs(urlsplit(tx["url"]).query)["state"][0]
    payload = {"code": "test-code", "state": state, "transaction": tx["transaction"]}
    exchange = await client.post(f"{AUTH}/entra/exchange", json=payload)
    assert exchange.status_code == 200
    assert_limited(await client.post(f"{AUTH}/entra/exchange", json=payload))

    payload = {**credentials(), "proof": exchange.json()["proof"]}
    assert (await client.post(f"{AUTH}/entra/link", json=payload)).status_code == 401
    assert_limited(await client.post(f"{AUTH}/entra/link", json=payload))
    assert calls == {"provider": 1, "password": 1}


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", ["peer", "account"])
async def test_concurrent_requests_share_one_budget(
    isolated_sessions, scope, monkeypatch
):
    monkeypatch.setattr(auth, "verify_password", lambda *_: False)
    if scope == "peer":
        monkeypatch.setitem(auth_rate_limits.CLIENT_LIMITS, "login", 3)
    else:
        monkeypatch.setattr(auth_rate_limits, "PASSWORD_ACCOUNT_LIMIT", 3)

    async def independent_session():
        async with isolated_sessions() as session:
            yield session

    async def login(index):
        peer = "192.0.2.1" if scope == "peer" else f"192.0.2.{index + 1}"
        email = (
            f"student{index}@astanait.edu.kz"
            if scope == "peer"
            else "student@astanait.edu.kz"
        )
        async with AsyncClient(
            transport=ASGITransport(app=app, client=(peer, 1234)),
            base_url="http://test",
        ) as client:
            return await client.post(f"{AUTH}/login", json=credentials(email))

    app.dependency_overrides[get_session] = independent_session
    try:
        responses = await asyncio.wait_for(
            asyncio.gather(*(login(index) for index in range(12))), timeout=15
        )
    finally:
        app.dependency_overrides.pop(get_session, None)
    assert [response.status_code for response in responses].count(401) == 3, [
        (response.status_code, response.json()) for response in responses
    ]
    blocked = [response for response in responses if response.status_code == 429]
    assert len(blocked) == 9
    for response in blocked:
        assert_limited(response)
