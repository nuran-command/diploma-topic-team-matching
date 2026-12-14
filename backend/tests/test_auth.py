from datetime import datetime, timezone

import jwt
import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy import delete, select

from app.core.config import Settings, settings
from app.core.security import signing_key, verify_password
from app.models import User
from app.models.enums import UserRole

REGISTRATION = {"email": "student@astanait.edu.kz", "password": "student-password-123", "full_name": "Nurdan Zhanabaev"}


@pytest.fixture(autouse=True)
def enable_legacy_registration(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_SELF_REGISTRATION", True)


@pytest.mark.asyncio
async def test_department_managed_access(client, session, monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_SELF_REGISTRATION", False)
    response = await client.post("/api/v1/auth/register", json=REGISTRATION)
    assert response.status_code == 403
    assert await session.scalar(select(User.id)) is None


@pytest_asyncio.fixture
async def account(client):
    response = await client.post("/api/v1/auth/register", json=REGISTRATION)
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_registration_stores_salted_password_hash(client, session, account):
    assert account["role"] == "STUDENT"
    assert "password" not in account and "hashed_password" not in account
    first = await session.get(User, account["id"])
    assert first.hashed_password != REGISTRATION["password"]
    assert verify_password(REGISTRATION["password"], first.hashed_password)
    response = await client.post("/api/v1/auth/register", json={**REGISTRATION, "email": "second@astanait.edu.kz"})
    assert response.status_code == 201
    second = await session.get(User, response.json()["id"])
    assert first.hashed_password != second.hashed_password
    assert verify_password(REGISTRATION["password"], second.hashed_password)


@pytest.mark.asyncio
async def test_registration_normalizes_email_and_rejects_duplicate(client, session):
    first = await client.post("/api/v1/auth/register", json={**REGISTRATION, "email": REGISTRATION["email"].upper()})
    assert first.status_code == 201
    assert first.json()["email"] == REGISTRATION["email"]
    duplicate = await client.post("/api/v1/auth/register", json=REGISTRATION)
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "Email is already registered"}
    assert len(list(await session.scalars(select(User.id)))) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    {"email": "not-an-email"},
    {"email": "student@gmail.com"},
    {"password": "short"},
    {"password": "я" * 7},
    {"password": "a" * 73},
    {"password": "я" * 37},
    {"full_name": " "},
    {"full_name": "Student\x00Name"},
    {"role": "ADMIN"},
    {"role": "DEPARTMENT_ADMIN"},
    {"role": "SUPERVISOR"},
])
async def test_registration_rejects_invalid_or_privileged_payload(client, session, changes):
    response = await client.post("/api/v1/auth/register", json={**REGISTRATION, **changes})
    assert response.status_code == 422
    assert await session.scalar(select(User.id)) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("password", ["a" * 72, "я" * 36])
async def test_password_byte_limit_round_trip(client, password):
    response = await client.post("/api/v1/auth/register", json={**REGISTRATION, "password": password})
    assert response.status_code == 201
    response = await client.post("/api/v1/auth/login", json={"email": REGISTRATION["email"], "password": password})
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_login_issues_jwt_and_authenticates_current_user(client, account):
    response = await client.post("/api/v1/auth/login", json={"email": REGISTRATION["email"].upper(), "password": REGISTRATION["password"]})
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert response.json()["token_type"] == "bearer"
    claims = jwt.decode(token, signing_key(), algorithms=["HS256"], issuer=settings.JWT_ISSUER, audience=settings.JWT_AUDIENCE)
    assert claims["sub"] == str(account["id"])
    assert claims["exp"] - claims["iat"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert claims["token_type"] == "access"
    assert "password" not in claims and "role" not in claims
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json() == account


@pytest.mark.asyncio
async def test_invalid_login_does_not_disclose_account_existence(client, account):
    responses = []
    for email, password in ((REGISTRATION["email"], "wrong-password"), ("missing@astanait.edu.kz", REGISTRATION["password"])):
        response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        responses.append(response.json())
    assert responses[0] == responses[1] == {"detail": "Invalid email or password"}


@pytest.mark.asyncio
@pytest.mark.parametrize("authorization", [None, "Basic credentials", "Bearer malformed-token", "Bearer"])
async def test_current_user_rejects_missing_or_malformed_credentials(client, authorization):
    headers = {} if authorization is None else {"Authorization": authorization}
    response = await client.get("/api/v1/auth/me", headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
@pytest.mark.parametrize("case", [
    "expired", "future", "issuer", "audience", "signature", "algorithm", "unsigned",
    "subject", "subject_range", "subject_unicode", "token_type", "unknown_user", "numeric_date",
    "missing_sub", "missing_iat", "missing_exp", "missing_iss", "missing_aud", "missing_token_type",
])
async def test_current_user_rejects_invalid_token_claims(client, account, case):
    now = int(datetime.now(timezone.utc).timestamp())
    claims = {"sub": str(account["id"]), "iat": now, "exp": now + 60, "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE, "token_type": "access"}
    key, algorithm = signing_key(), "HS256"
    if case.startswith("missing_"):
        claims.pop(case.removeprefix("missing_"))
    elif case == "expired":
        claims.update(iat=now - 120, exp=now - 60)
    elif case == "future":
        claims.update(iat=now + 60, exp=now + 120)
    elif case == "signature":
        key = "wrong-signature-key-" * 4
    elif case == "algorithm":
        algorithm = "HS512"
    elif case == "unsigned":
        key, algorithm = "", "none"
    else:
        claim, value = {
            "issuer": ("iss", "another-api"),
            "audience": ("aud", "another-client"),
            "subject": ("sub", "-1"),
            "subject_range": ("sub", "2147483648"),
            "subject_unicode": ("sub", "١"),
            "token_type": ("token_type", "refresh"),
            "unknown_user": ("sub", "2147483647"),
            "numeric_date": ("exp", str(now + 60)),
        }[case]
        claims[claim] = value
    token = jwt.encode(claims, key, algorithm=algorithm)
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_deleted_account_invalidates_existing_token(client, session, account):
    response = await client.post("/api/v1/auth/login", json={"email": REGISTRATION["email"], "password": REGISTRATION["password"]})
    token = response.json()["access_token"]
    await session.execute(delete(User).where(User.id == account["id"]))
    await session.commit()
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [UserRole.SUPERVISOR, UserRole.DEPARTMENT_ADMIN])
async def test_authentication_uses_current_database_account(client, session, account, role):
    response = await client.post("/api/v1/auth/login", json={"email": REGISTRATION["email"], "password": REGISTRATION["password"]})
    token = response.json()["access_token"]
    user = await session.get(User, account["id"])
    user.role = role
    await session.commit()
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["role"] == role.value


@pytest.mark.parametrize("secret", ["short", "generate_a_random_secure_secret_key_here", "diploma-matching-secret-key-change-in-production"])
def test_settings_reject_unsafe_signing_keys(secret):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, SECRET_KEY=secret)


def test_missing_signing_key_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "SECRET_KEY", None)
    with pytest.raises(RuntimeError, match="Configure SECRET_KEY"):
        signing_key()
