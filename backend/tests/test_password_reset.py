from datetime import datetime, timedelta, timezone
from hashlib import sha256

import jwt
import pytest
import pytest_asyncio
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.security import (
    PENDING_ACTIVATION_PASSWORD,
    hash_password,
    signing_key,
    verify_password,
)
from app.models import StudentProfile, User
from app.models.enums import DevelopmentRole, UserRole
from tests.helpers import authorization
from tests.program_helpers import study_program_id

OLD_PASSWORD = "OriginalPassword2026!"
NEW_PASSWORD = "RecoveredPassword2026!"
RESET_PATH = "/api/v1/auth/reset-password"


async def issue(client, headers, user_id):
    return await client.post(
        f"/api/v1/admin/users/{user_id}/password-reset",
        headers=headers,
        json={"identity_confirmed": True},
    )


async def redeem(client, token, password=NEW_PASSWORD):
    return await client.post(RESET_PATH, json={"token": token, "password": password})


@pytest_asyncio.fixture
async def reset_account(session, actors):
    user = User(
        email="recovery@astanait.edu.kz",
        full_name="Account owner",
        role=UserRole.STUDENT,
        hashed_password=hash_password(OLD_PASSWORD),
    )
    session.add(user)
    await session.commit()
    return user, authorization(actors[UserRole.DEPARTMENT_ADMIN])


@pytest.mark.asyncio
@pytest.mark.parametrize("role", list(UserRole))
async def test_reset_login_and_old_jwt_revocation_for_all_roles(
    client, session, actors, role
):
    user = actors[role]
    user.hashed_password = hash_password(OLD_PASSWORD)
    await session.commit()
    old_headers = authorization(user)
    claims = jwt.decode(
        old_headers["Authorization"].split()[1], options={"verify_signature": False}
    )
    claims.pop("ver")
    legacy_headers = {
        "Authorization": "Bearer "
        + jwt.encode(claims, signing_key(), algorithm="HS256")
    }
    assert (
        await client.get("/api/v1/auth/me", headers=legacy_headers)
    ).status_code == 200
    result = await issue(
        client, authorization(actors[UserRole.DEPARTMENT_ADMIN]), user.id
    )
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    token = result.json()["reset_token"]
    assert (
        len(token) == 43
        and user.password_reset_token_hash == sha256(token.encode()).hexdigest()
    )
    assert (
        timedelta(minutes=29)
        < user.password_reset_expires_at - datetime.now(timezone.utc)
        <= timedelta(minutes=30)
    )
    assert (
        await client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
    ).status_code == 401
    response = await redeem(client, token)
    assert response.status_code == 204 and response.content == b""
    assert response.headers["cache-control"] == "no-store"
    assert user.auth_version == 1 and verify_password(
        NEW_PASSWORD, user.hashed_password
    )
    assert (
        user.password_reset_token_hash is None
        and user.password_reset_expires_at is None
    )
    assert (await redeem(client, token, OLD_PASSWORD)).status_code == 400
    for headers in [old_headers, legacy_headers]:
        rejected = await client.get("/api/v1/auth/me", headers=headers)
        assert (
            rejected.status_code == 401
            and rejected.headers["www-authenticate"] == "Bearer"
        )
    assert (
        await client.post(
            "/api/v1/auth/login", json={"email": user.email, "password": OLD_PASSWORD}
        )
    ).status_code == 401
    login = await client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": NEW_PASSWORD}
    )
    assert login.status_code == 200
    identity = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert identity.status_code == 200 and identity.json()["role"] == role.value
    assert (
        not {
            "auth_version",
            "password_reset_token_hash",
            "password_reset_expires_at",
            "password_reset_issued_at",
            "hashed_password",
        }
        & identity.json().keys()
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, UserRole.STUDENT, UserRole.SUPERVISOR])
async def test_reset_issuance_requires_admin(client, reset_account, actors, role):
    user, headers = reset_account
    response = await issue(client, authorization(actors[role]) if role else {}, user.id)
    assert response.status_code == (401 if role is None else 403)
    assert user.password_reset_token_hash is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"identity_confirmed": False},
        {"identity_confirmed": "true"},
        {"identity_confirmed": 1},
        {"identity_confirmed": True, "expires_in": 999999},
    ],
)
async def test_reset_issuance_requires_identity_confirmation(
    client, reset_account, body
):
    user, headers = reset_account
    response = await client.post(
        f"/api/v1/admin/users/{user.id}/password-reset", headers=headers, json=body
    )
    assert response.status_code == 422 and user.password_reset_token_hash is None


@pytest.mark.asyncio
async def test_reset_issuance_resource_and_pending_account_checks(
    client, session, reset_account
):
    user, headers = reset_account
    assert (await issue(client, headers, 2147483647)).status_code == 404
    assert (await issue(client, headers, 0)).status_code == 422
    user.hashed_password = PENDING_ACTIVATION_PASSWORD
    await session.commit()
    assert (await issue(client, headers, user.id)).status_code == 409


@pytest.mark.asyncio
async def test_reset_reissue_cooldown_rotation_and_consumption(
    client, session, reset_account
):
    user, headers = reset_account
    first = (await issue(client, headers, user.id)).json()["reset_token"]
    limited = await issue(client, headers, user.id)
    assert limited.status_code == 429 and 1 <= int(limited.headers["retry-after"]) <= 60
    await session.refresh(user)
    assert user.password_reset_token_hash == sha256(first.encode()).hexdigest()
    assert (
        verify_password(OLD_PASSWORD, user.hashed_password) and user.auth_version == 0
    )
    user.password_reset_issued_at -= timedelta(minutes=2)
    await session.commit()
    second = (await issue(client, headers, user.id)).json()["reset_token"]
    assert first != second
    assert (await redeem(client, first)).status_code == 400
    assert (await redeem(client, second)).status_code == 204
    assert (await issue(client, headers, user.id)).status_code == 429


@pytest.mark.asyncio
async def test_reset_invalid_tokens_skip_hashing_and_share_error(
    client, session, reset_account, monkeypatch
):
    from app.services import password_reset

    user, headers = reset_account
    token = (await issue(client, headers, user.id)).json()["reset_token"]
    user.password_reset_issued_at = datetime.now(timezone.utc) - timedelta(minutes=31)
    user.password_reset_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await session.commit()

    def unexpected_hash(password):
        raise AssertionError("Invalid reset tokens must not trigger password hashing")

    monkeypatch.setattr(password_reset, "hash_password", unexpected_hash)
    expired, unknown = await redeem(client, token), await redeem(client, "x" * 43)
    assert expired.status_code == unknown.status_code == 400
    assert (
        expired.json()
        == unknown.json()
        == {"detail": "Invalid or expired password reset token"}
    )
    await session.refresh(user)
    assert user.auth_version == 0 and verify_password(
        OLD_PASSWORD, user.hashed_password
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "changes",
    [
        {"password": "short"},
        {"password": "a" * 73},
        {"password": "я" * 37},
        {"token": "x" * 42},
        {"token": "x" * 44},
        {"token": "!" * 43},
        {"user_id": 1},
        {"email": "other@astanait.edu.kz"},
        {"role": "DEPARTMENT_ADMIN"},
    ],
)
async def test_reset_payload_validation_keeps_token(client, reset_account, changes):
    user, headers = reset_account
    token = (await issue(client, headers, user.id)).json()["reset_token"]
    response = await client.post(
        RESET_PATH, json={"token": token, "password": NEW_PASSWORD, **changes}
    )
    assert response.status_code == 422
    assert (
        user.password_reset_token_hash == sha256(token.encode()).hexdigest()
        and user.auth_version == 0
    )


@pytest.mark.asyncio
async def test_activation_and_reset_tokens_are_not_interchangeable(
    client, session, reset_account
):
    from tests.test_activation import activate, issue as issue_activation

    user, headers = reset_account
    reset_token = (await issue(client, headers, user.id)).json()["reset_token"]
    assert (await activate(client, reset_token)).status_code == 400
    pending = User(
        email="pending-reset@astanait.edu.kz",
        full_name="Pending",
        role=UserRole.STUDENT,
        hashed_password=PENDING_ACTIVATION_PASSWORD,
    )
    session.add(pending)
    await session.commit()
    token = (await issue_activation(client, headers, pending.id)).json()[
        "activation_token"
    ]
    assert (await redeem(client, token)).status_code == 400
    assert (await activate(client, token)).status_code == 204


@pytest.mark.asyncio
async def test_role_change_revokes_reset_but_noop_keeps_it(client, reset_account):
    user, headers = reset_account
    token = (await issue(client, headers, user.id)).json()["reset_token"]
    path = f"/api/v1/admin/users/{user.id}/role"
    assert (
        await client.patch(path, headers=headers, json={"role": "STUDENT"})
    ).status_code == 200
    assert user.password_reset_token_hash == sha256(token.encode()).hexdigest()
    assert (
        await client.patch(path, headers=headers, json={"role": "SUPERVISOR"})
    ).status_code == 200
    assert (
        user.password_reset_token_hash is None
        and user.password_reset_expires_at is None
    )
    assert (await redeem(client, token)).status_code == 400


@pytest.mark.asyncio
async def test_reset_preserves_profile_and_other_account_sessions(
    client, session, reset_account, actors
):
    user, headers = reset_account
    profile = StudentProfile(
        user_id=user.id,
        student_id="RESET-OWNER",
        primary_role=DevelopmentRole.BACKEND,
        program_id=await study_program_id(session),
        gpa=3.5,
        bio="Owner biography",
    )
    session.add(profile)
    await session.commit()
    profile_id, program_id = profile.id, profile.program_id
    unrelated = authorization(actors[UserRole.SUPERVISOR])
    token = (await issue(client, headers, user.id)).json()["reset_token"]
    assert (await redeem(client, token)).status_code == 204
    await session.refresh(profile)
    assert profile.id == profile_id and profile.program_id == program_id
    assert (
        profile.gpa == 3.5
        and profile.bio == "Owner biography"
        and profile.student_id == "RESET-OWNER"
    )
    assert (await client.get("/api/v1/auth/me", headers=unrelated)).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["issue", "redeem"])
async def test_reset_database_failure_rolls_back(
    client, session, reset_account, monkeypatch, operation
):
    user, headers = reset_account
    user_id = user.id
    token = None
    if operation == "redeem":
        token = (await issue(client, headers, user_id)).json()["reset_token"]
    original = session.flush

    async def fail_flush(*args, **kwargs):
        await original(*args, **kwargs)
        raise OperationalError("reset", {}, Exception("simulated failure"))

    monkeypatch.setattr(session, "flush", fail_flush)
    response = (
        await issue(client, headers, user_id)
        if operation == "issue"
        else await redeem(client, token)
    )
    assert response.status_code == 503
    monkeypatch.setattr(session, "flush", original)
    user = await session.get(User, user_id)
    assert user.auth_version == 0 and verify_password(
        OLD_PASSWORD, user.hashed_password
    )
    assert user.password_reset_token_hash == (
        sha256(token.encode()).hexdigest() if token else None
    )
    if token:
        assert (await redeem(client, token)).status_code == 204


@pytest.mark.asyncio
@pytest.mark.parametrize("version", [True, -1, "0", 1.5, None, 2147483648])
async def test_invalid_jwt_auth_versions_are_rejected(client, reset_account, version):
    user, headers = reset_account
    claims = jwt.decode(
        authorization(user)["Authorization"].split()[1],
        options={"verify_signature": False},
    )
    claims["ver"] = version
    token = jwt.encode(claims, signing_key(), algorithm="HS256")
    assert (
        await client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
    ).status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case", ["unpaired", "missing_issue_time", "invalid_expiry", "negative_version"]
)
async def test_reset_database_constraints(session, reset_account, case):
    user, headers = reset_account
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            if case == "negative_version":
                user.auth_version = -1
            else:
                user.password_reset_token_hash = "a" * 64
                if case != "unpaired":
                    user.password_reset_expires_at = datetime.now(timezone.utc)
                if case == "invalid_expiry":
                    user.password_reset_issued_at = (
                        user.password_reset_expires_at + timedelta(minutes=1)
                    )
            await session.flush()
