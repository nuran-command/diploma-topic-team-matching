from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.config import settings
from app.core.security import signing_key, verify_password
from app.models import StudentProfile, StudyProgram, SupervisorProfile, User
from app.models.enums import UserRole
from tests.helpers import authorization
from tests.test_import_preview import SUPERVISOR_HEADERS, csv_body, import_data, preview

CONFIRM = "/api/v1/admin/imports/confirm"


def student_csv(count=2):
    return csv_body([[f"import-{index}@astanait.edu.kz", f"Student {index}", f"IMPORT-{index}", "se", "BACKEND"] for index in range(count)])


async def confirmation_token(client, headers, body, role="STUDENT"):
    response = await preview(client, headers, body, role)
    assert response.status_code == 200 and response.json()["can_import"] is True
    return response.json()["confirmation_token"]


async def confirm(client, headers, body, token, role="STUDENT"):
    return await client.post(CONFIRM, params={"role": role}, content=body, headers={**headers, "Content-Type": "text/csv", "X-Import-Preview-Token": token})


@pytest.mark.asyncio
async def test_confirm_students_creates_confirmed_profiles_and_rejects_replay(client, session, import_data):
    body, headers = student_csv(), import_data["headers"]
    token = await confirmation_token(client, headers, body)
    response = await confirm(client, headers, body, token)
    assert response.status_code == 201
    data = response.json()
    assert data["role"] == "STUDENT" and data["imported_rows"] == 2
    assert data["persisted"] is True and data["activation_required"] is True
    assert len(data["users"]) == 2
    program = await session.scalar(select(StudyProgram).where(StudyProgram.code == "SE"))
    for index, item in enumerate(data["users"]):
        assert set(item) == {"id", "email", "full_name", "role", "created_at"}
        profile = await session.scalar(select(StudentProfile).where(StudentProfile.user_id == item["id"]))
        assert profile.student_id == f"IMPORT-{index}" and profile.program_id == program.id
        assert profile.primary_role.value == "BACKEND"
        assert await session.get(SupervisorProfile, item["id"]) is None
    assert (await confirm(client, headers, body, token)).status_code == 409
    assert await session.scalar(select(func.count()).select_from(User).where(User.email.like("import-%"))) == 2


@pytest.mark.asyncio
async def test_confirm_supervisors_creates_zero_quota_profiles(client, session, import_data):
    body = csv_body([["teacher-import@astanait.edu.kz", "Teacher", " Software Engineering "], ["teacher-empty@astanait.edu.kz", "Other teacher", ""]], SUPERVISOR_HEADERS)
    token = await confirmation_token(client, import_data["headers"], body, "SUPERVISOR")
    response = await confirm(client, import_data["headers"], body, token, "SUPERVISOR")
    assert response.status_code == 201
    for item, department in zip(response.json()["users"], ["Software Engineering", None]):
        assert item["role"] == "SUPERVISOR"
        profile = await session.get(SupervisorProfile, item["id"])
        assert profile.department == department and profile.max_teams == 0
        assert await session.scalar(select(StudentProfile.id).where(StudentProfile.user_id == item["id"])) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, UserRole.STUDENT, UserRole.SUPERVISOR])
async def test_confirm_access(client, import_data, role):
    headers = authorization(import_data["actors"][role]) if role else {}
    response = await confirm(client, headers, student_csv(), "invalid")
    assert response.status_code == (401 if role is None else 403)


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["body", "role", "admin", "expired", "invalid", "access_token", "wrong_type"])
async def test_confirmation_is_bound_to_preview(client, session, import_data, change):
    body, headers = student_csv(), import_data["headers"]
    token = await confirmation_token(client, headers, body)
    role = "STUDENT"
    if change == "body":
        body += b"\r\n"
    elif change == "role":
        role = "SUPERVISOR"
    elif change == "admin":
        admin = User(email="second-admin@astanait.edu.kz", full_name="Other admin", role=UserRole.DEPARTMENT_ADMIN, hashed_password="hash")
        session.add(admin)
        await session.commit()
        headers = authorization(admin)
    elif change == "invalid":
        token = "invalid"
    elif change == "access_token":
        token = headers["Authorization"].split()[1]
    else:
        claims = jwt.decode(token, signing_key(), algorithms=["HS256"], audience="diploma-csv-import", issuer=settings.JWT_ISSUER)
        if change == "expired":
            claims["iat"] = datetime.now(timezone.utc) - timedelta(minutes=20)
            claims["exp"] = datetime.now(timezone.utc) - timedelta(minutes=5)
        else:
            claims["token_type"] = "access"
        token = jwt.encode(claims, signing_key(), algorithm="HS256")
    assert (await confirm(client, headers, body, token, role)).status_code == 409
    assert await session.scalar(select(func.count()).select_from(User).where(User.email.like("import-%"))) == 0


@pytest.mark.asyncio
async def test_preview_token_cannot_authenticate_or_include_invalid_rows(client, import_data):
    token = await confirmation_token(client, import_data["headers"], student_csv())
    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401
    body = csv_body([["not-an-email", "Student", "ST-1", "SE", "BACKEND"]])
    response = await preview(client, import_data["headers"], body)
    assert response.json()["confirmation_token"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["email", "student_id", "program", "domain"])
async def test_confirm_revalidates_against_current_data(client, session, import_data, monkeypatch, change):
    body, headers = student_csv(), import_data["headers"]
    token = await confirmation_token(client, headers, body)
    if change == "email":
        session.add(User(email="import-1@astanait.edu.kz", full_name="New registration", role=UserRole.STUDENT, hashed_password="hash"))
    elif change == "student_id":
        profile = await session.scalar(select(StudentProfile))
        profile.student_id = "IMPORT-1"
    elif change == "program":
        (await session.scalar(select(StudyProgram))).code = "CS"
    else:
        monkeypatch.setattr(settings, "UNIVERSITY_EMAIL_DOMAINS", ["other.edu.kz"])
    await session.commit()
    before = await session.scalar(select(func.count()).select_from(User))
    response = await confirm(client, headers, body, token)
    assert response.status_code == 409
    assert response.json()["detail"]["preview"]["can_import"] is False
    assert await session.scalar(select(func.count()).select_from(User)) == before
    assert await session.scalar(select(User.id).where(User.email == "import-0@astanait.edu.kz")) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["integrity", "database"])
async def test_profile_insert_failure_rolls_back_every_account(client, session, import_data, monkeypatch, failure):
    body, headers = student_csv(), import_data["headers"]
    token = await confirmation_token(client, headers, body)
    before = await session.scalar(select(func.count()).select_from(StudentProfile))
    original_flush = session.flush
    calls = 0

    async def fail_after_profiles(*args, **kwargs):
        nonlocal calls
        await original_flush(*args, **kwargs)
        calls += 1
        if calls == 2:
            exception = IntegrityError if failure == "integrity" else OperationalError
            raise exception("insert", {}, Exception("simulated failure"))

    monkeypatch.setattr(session, "flush", fail_after_profiles)
    response = await confirm(client, headers, body, token)
    assert response.status_code == (409 if failure == "integrity" else 503)
    assert await session.scalar(select(func.count()).select_from(StudentProfile)) == before
    assert await session.scalar(select(func.count()).select_from(User).where(User.email.like("import-%"))) == 0


@pytest.mark.asyncio
async def test_imported_accounts_have_no_usable_password(client, session, import_data):
    body, headers = student_csv(1), import_data["headers"]
    response = await confirm(client, headers, body, await confirmation_token(client, headers, body))
    assert response.status_code == 201
    user = await session.get(User, response.json()["users"][0]["id"])
    for password in ("!pending-activation", "DemoStudent2026!", "password123"):
        assert verify_password(password, user.hashed_password) is False
        assert (await client.post("/api/v1/auth/login", json={"email": user.email, "password": password})).status_code == 401
    assert (await client.post("/api/v1/auth/register", json={"email": user.email, "password": "NewPassword2026!", "full_name": "Other person"})).status_code == 409


@pytest.mark.asyncio
async def test_confirmation_requires_token_and_bounded_raw_csv(client, import_data):
    headers = import_data["headers"]
    body = student_csv()
    token = await confirmation_token(client, headers, body)
    assert (await client.post(CONFIRM + "?role=STUDENT", content=body, headers={**headers, "Content-Type": "text/csv"})).status_code == 422
    assert (await confirm(client, headers, body, "x" * 2049)).status_code == 422
    assert (await client.post(CONFIRM + "?role=STUDENT", json={}, headers={**headers, "X-Import-Preview-Token": token})).status_code == 415
    assert (await confirm(client, headers, b"x" * (1024 * 1024 + 1), token)).status_code == 413
