from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.security import PENDING_ACTIVATION_PASSWORD, verify_password
from app.models import StudentProfile, SupervisorProfile, User
from app.models.enums import UserRole
from tests.helpers import authorization
from tests.test_import_confirmation import confirm, confirmation_token, student_csv
from tests.test_import_preview import SUPERVISOR_HEADERS, csv_body, import_data

ACTIVATE = "/api/v1/auth/activate"
PASSWORD = "NewOwnerPassword2026!"


@pytest_asyncio.fixture
async def pending_account(session, actors):
    user = User(email="pending-owner@astanait.edu.kz", full_name="Pending owner", role=UserRole.STUDENT, hashed_password=PENDING_ACTIVATION_PASSWORD)
    session.add(user)
    await session.commit()
    return user, authorization(actors[UserRole.DEPARTMENT_ADMIN])


async def issue(client, headers, user_id):
    return await client.post(f"/api/v1/admin/users/{user_id}/activation", headers=headers, json={"identity_confirmed": True})


async def activate(client, token, password=PASSWORD):
    return await client.post(ACTIVATE, json={"token": token, "password": password})


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["STUDENT", "SUPERVISOR"])
async def test_import_activation_login_and_preserved_profile(client, session, import_data, role):
    headers = import_data["headers"]
    body = student_csv(1) if role == "STUDENT" else csv_body([["import-teacher@astanait.edu.kz", "Teacher", "SE"]], SUPERVISOR_HEADERS)
    imported = await confirm(client, headers, body, await confirmation_token(client, headers, body, role), role)
    user_data = imported.json()["users"][0]
    credentials = {"email": user_data["email"], "password": PASSWORD}
    assert (await client.post("/api/v1/auth/login", json=credentials)).status_code == 401
    issued = await issue(client, headers, user_data["id"])
    assert issued.status_code == 200 and issued.headers["cache-control"] == "no-store"
    token = issued.json()["activation_token"]
    assert len(token) == 43
    user = await session.get(User, user_data["id"])
    assert user.activation_token_hash == sha256(token.encode()).hexdigest() and user.activation_token_hash != token
    assert timedelta(minutes=29) < user.activation_expires_at - datetime.now(timezone.utc) <= timedelta(minutes=30)
    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401
    result = await activate(client, token)
    assert result.status_code == 204 and result.content == b"" and result.headers["cache-control"] == "no-store"
    assert verify_password(PASSWORD, user.hashed_password)
    assert user.activation_token_hash is None and user.activation_expires_at is None
    assert (await activate(client, token, "AnotherPassword2026!")).status_code == 400
    assert (await issue(client, headers, user_data["id"])).status_code == 409
    login = await client.post("/api/v1/auth/login", json=credentials)
    assert login.status_code == 200
    identity = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert identity.json() == user_data
    assert not {"activation_token_hash", "activation_expires_at", "hashed_password"} & identity.json().keys()
    if role == "STUDENT":
        profile = await session.scalar(select(StudentProfile).where(StudentProfile.user_id == user_data["id"]))
        assert profile.student_id == "IMPORT-0" and profile.program_id is not None
    else:
        profile = await session.get(SupervisorProfile, user_data["id"])
        assert profile.department == "SE" and profile.max_teams == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, UserRole.STUDENT, UserRole.SUPERVISOR])
async def test_issue_role_guards(client, pending_account, actors, role):
    user, admin_headers = pending_account
    headers = authorization(actors[role]) if role else {}
    response = await issue(client, headers, user.id)
    assert response.status_code == (401 if role is None else 403)
    assert user.activation_token_hash is None


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [{}, {"identity_confirmed": False}, {"identity_confirmed": "true"}, {"identity_confirmed": 1}, {"identity_confirmed": True, "expires_in": 999999}])
async def test_issue_requires_explicit_identity_confirmation(client, pending_account, body):
    user, headers = pending_account
    response = await client.post(f"/api/v1/admin/users/{user.id}/activation", headers=headers, json=body)
    assert response.status_code == 422 and user.activation_token_hash is None


@pytest.mark.asyncio
async def test_issue_rejects_missing_and_regular_accounts(client, pending_account, actors):
    user, headers = pending_account
    actor_ids = [actor.id for actor in actors.values()]
    assert (await issue(client, headers, 2147483647)).status_code == 404
    for actor_id in actor_ids:
        assert (await issue(client, headers, actor_id)).status_code == 409
    assert (await issue(client, headers, 0)).status_code == 422


@pytest.mark.asyncio
async def test_reissue_invalidates_old_token_and_keeps_account_locked(client, pending_account):
    user, headers = pending_account
    first = (await issue(client, headers, user.id)).json()["activation_token"]
    second = (await issue(client, headers, user.id)).json()["activation_token"]
    assert first != second and user.hashed_password == PENDING_ACTIVATION_PASSWORD
    assert (await activate(client, first)).status_code == 400
    assert (await activate(client, second)).status_code == 204


@pytest.mark.asyncio
async def test_expired_unknown_tokens_have_same_error_and_skip_hashing(client, session, pending_account, monkeypatch):
    from app.services import activation

    user, headers = pending_account
    token = (await issue(client, headers, user.id)).json()["activation_token"]
    user.activation_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await session.commit()

    def unexpected_hash(password):
        raise AssertionError("Invalid tokens must not trigger password hashing")

    monkeypatch.setattr(activation, "hash_password", unexpected_hash)
    expired, unknown = await activate(client, token), await activate(client, "x" * 43)
    assert expired.status_code == unknown.status_code == 400
    assert expired.json() == unknown.json() == {"detail": "Invalid or expired activation token"}
    await session.refresh(user)
    assert user.hashed_password == PENDING_ACTIVATION_PASSWORD and user.activation_token_hash is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [{"password": "short"}, {"password": "a" * 73}, {"password": "я" * 37}, {"token": "x" * 42}, {"token": "x" * 44}, {"token": "!" * 43}, {"user_id": 1}, {"email": "other@astanait.edu.kz"}, {"role": "DEPARTMENT_ADMIN"}])
async def test_activation_payload_validation_does_not_consume_token(client, pending_account, changes):
    user, headers = pending_account
    token = (await issue(client, headers, user.id)).json()["activation_token"]
    response = await client.post(ACTIVATE, json={"token": token, "password": PASSWORD, **changes})
    assert response.status_code == 422
    assert user.hashed_password == PENDING_ACTIVATION_PASSWORD
    assert user.activation_token_hash == sha256(token.encode()).hexdigest()


@pytest.mark.asyncio
async def test_role_change_revokes_pending_activation(client, session, pending_account):
    user, headers = pending_account
    token = (await issue(client, headers, user.id)).json()["activation_token"]
    response = await client.patch(f"/api/v1/admin/users/{user.id}/role", headers=headers, json={"role": "SUPERVISOR"})
    assert response.status_code == 200
    assert user.activation_token_hash is None and user.activation_expires_at is None
    assert (await activate(client, token)).status_code == 400


@pytest.mark.asyncio
async def test_failed_activation_rolls_back_password_and_token(client, session, pending_account, monkeypatch):
    user, headers = pending_account
    user_id = user.id
    token = (await issue(client, headers, user_id)).json()["activation_token"]
    original_flush = session.flush

    async def fail_flush(*args, **kwargs):
        await original_flush(*args, **kwargs)
        raise OperationalError("update", {}, Exception("simulated failure"))

    monkeypatch.setattr(session, "flush", fail_flush)
    assert (await activate(client, token)).status_code == 503
    monkeypatch.setattr(session, "flush", original_flush)
    user = await session.get(User, user_id)
    assert user.hashed_password == PENDING_ACTIVATION_PASSWORD
    assert user.activation_token_hash == sha256(token.encode()).hexdigest()
    assert (await activate(client, token)).status_code == 204


@pytest.mark.asyncio
async def test_activation_fields_must_be_paired(session, pending_account):
    user, headers = pending_account
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            user.activation_token_hash = "a" * 64
            await session.flush()
