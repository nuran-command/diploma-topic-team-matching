import json
from datetime import datetime

import pytest
from sqlalchemy import func, select, text

from app.models import AdminAuditEvent, SupervisorProfile, User
from app.models.enums import UserRole
from tests.helpers import authorization
from tests.program_helpers import study_program_id
from tests.test_import_confirmation import confirm, confirmation_token, student_csv
from tests.test_password_reset import issue as issue_reset, redeem
from tests.test_workflow_concurrency import compete, concurrent_workflow

AUDIT = "/api/v1/admin/audit-log"


async def assign_role(client, headers, user_id, role):
    return await client.patch(
        f"/api/v1/admin/users/{user_id}/role", headers=headers, json={"role": role}
    )


async def set_quota(client, headers, user_id, max_teams):
    return await client.put(
        f"/api/v1/admin/supervisors/{user_id}/quota",
        headers=headers,
        json={"max_teams": max_teams},
    )


async def deactivate(client, headers, user_id):
    return await client.post(
        f"/api/v1/admin/users/{user_id}/deactivate", headers=headers
    )


@pytest.mark.asyncio
async def test_admin_actions_record_only_expected_metadata(client, session, actors):
    await study_program_id(session)
    await session.commit()
    admin = actors[UserRole.DEPARTMENT_ADMIN]
    headers = authorization(admin)
    actor_id = admin.id
    student_id = actors[UserRole.STUDENT].id
    supervisor_id = actors[UserRole.SUPERVISOR].id

    assert (
        await assign_role(client, headers, student_id, "SUPERVISOR")
    ).status_code == 200
    assert (
        await assign_role(client, headers, student_id, "SUPERVISOR")
    ).status_code == 200
    assert (await set_quota(client, headers, supervisor_id, 3)).status_code == 200
    assert (await set_quota(client, headers, supervisor_id, 3)).status_code == 200

    body = student_csv()
    confirmation = await confirmation_token(client, headers, body)
    assert len((await client.get(AUDIT, headers=headers)).json()["items"]) == 2
    assert (await confirm(client, headers, body, confirmation)).status_code == 201
    assert (await confirm(client, headers, body, confirmation)).status_code == 409

    issued = await issue_reset(client, headers, supervisor_id)
    assert issued.status_code == 200
    reset = issued.json()["reset_token"]
    password = "NewAuditPassword2026!"
    assert (await redeem(client, reset, password)).status_code == 204

    assert (await deactivate(client, headers, supervisor_id)).status_code == 200
    assert (await deactivate(client, headers, supervisor_id)).status_code == 200
    assert (await issue_reset(client, headers, supervisor_id)).status_code == 409

    response = await client.get(AUDIT, headers=headers)
    assert (
        response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    )
    page = response.json()
    events = page["items"]
    assert page["next_before_id"] is None
    expected = [
        ("ACCOUNT_DEACTIVATED", supervisor_id, {}),
        ("PASSWORD_RESET_ISSUED", supervisor_id, {}),
        ("CSV_IMPORTED", None, {"role": "STUDENT", "imported_rows": 2}),
        ("QUOTA_CHANGED", supervisor_id, {"previous_max_teams": 0, "new_max_teams": 3}),
        (
            "ROLE_CHANGED",
            student_id,
            {"previous_role": "STUDENT", "new_role": "SUPERVISOR"},
        ),
    ]
    assert [
        (e["action"], e["target_user_id"], e["details"]) for e in events
    ] == expected
    assert {e["actor_id"] for e in events} == {actor_id}
    assert all(
        datetime.fromisoformat(e["created_at"]).tzinfo is not None for e in events
    )
    rows = (
        await session.scalars(
            select(AdminAuditEvent).order_by(AdminAuditEvent.id.desc())
        )
    ).all()
    assert [row.id for row in rows] == [event["id"] for event in events]
    stored_metadata = json.dumps([row.details for row in rows])
    for secret in (
        "password",
        "token",
        "@astanait.edu.kz",
        "IMPORT-0",
        headers["Authorization"],
        confirmation,
        reset,
        password,
    ):
        assert secret not in stored_metadata and secret not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, UserRole.STUDENT, UserRole.SUPERVISOR])
async def test_audit_log_access_requires_admin(client, actors, role):
    headers = authorization(actors[role]) if role else {}
    response = await client.get(AUDIT, headers=headers)
    assert response.status_code == (401 if role is None else 403)


@pytest.mark.asyncio
async def test_audit_log_rejects_deactivated_admin(client, session, actors):
    second = User(
        email="second-audit@astanait.edu.kz",
        full_name="Second admin",
        hashed_password="hash",
        role=UserRole.DEPARTMENT_ADMIN,
    )
    session.add(second)
    await session.commit()
    second_headers = authorization(second)
    admin = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    assert (await deactivate(client, admin, second.id)).status_code == 200
    assert (await client.get(AUDIT, headers=second_headers)).status_code == 401


@pytest.mark.asyncio
async def test_audit_filters_and_cursor_skip_newer_entries(client, session, actors):
    first = actors[UserRole.DEPARTMENT_ADMIN]
    second = User(
        email="second-actor@astanait.edu.kz",
        full_name="Second admin",
        hashed_password="hash",
        role=UserRole.DEPARTMENT_ADMIN,
    )
    session.add(second)
    await session.commit()
    first_headers, second_headers = authorization(first), authorization(second)
    supervisor_id = actors[UserRole.SUPERVISOR].id

    for max_teams, headers in (
        (1, first_headers),
        (2, second_headers),
        (3, first_headers),
    ):
        assert (
            await set_quota(client, headers, supervisor_id, max_teams)
        ).status_code == 200
    first_page = (
        await client.get(AUDIT, headers=first_headers, params={"limit": 2})
    ).json()
    assert [item["details"]["new_max_teams"] for item in first_page["items"]] == [3, 2]
    cursor = first_page["next_before_id"]
    assert cursor == first_page["items"][-1]["id"]
    assert (
        await deactivate(client, first_headers, actors[UserRole.STUDENT].id)
    ).status_code == 200
    second_page = (
        await client.get(AUDIT, headers=first_headers, params={"before_id": cursor})
    ).json()
    assert [item["details"]["new_max_teams"] for item in second_page["items"]] == [1]
    assert second_page["next_before_id"] is None
    filtered = await client.get(
        AUDIT,
        headers=first_headers,
        params={"actor_id": first.id, "action": "QUOTA_CHANGED"},
    )
    assert [item["details"]["new_max_teams"] for item in filtered.json()["items"]] == [
        3,
        1,
    ]
    for params in (
        {"action": "unknown"},
        {"actor_id": 0},
        {"before_id": 0},
        {"limit": 101},
    ):
        assert (
            await client.get(AUDIT, headers=first_headers, params=params)
        ).status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "operation", ["role", "quota", "import", "reset", "deactivate"]
)
async def test_audit_insert_failure_rolls_back_admin_change(
    client, session, actors, operation
):
    await study_program_id(session)
    await session.commit()
    headers = authorization(actors[UserRole.DEPARTMENT_ADMIN])
    student_id, supervisor_id = (
        actors[UserRole.STUDENT].id,
        actors[UserRole.SUPERVISOR].id,
    )
    body = student_csv(1)
    confirmation = await confirmation_token(client, headers, body)
    await session.execute(
        text(
            """
        CREATE FUNCTION pg_temp.reject_audit_record() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'simulated audit insert failure' USING ERRCODE = '55000';
        END
        $$
    """
        )
    )
    await session.execute(
        text(
            """
        CREATE TRIGGER reject_audit_record BEFORE INSERT ON admin_audit_events
        FOR EACH ROW EXECUTE FUNCTION pg_temp.reject_audit_record()
    """
        )
    )
    await session.commit()

    requests = {
        "role": lambda: assign_role(client, headers, student_id, "SUPERVISOR"),
        "quota": lambda: set_quota(client, headers, supervisor_id, 4),
        "import": lambda: confirm(client, headers, body, confirmation),
        "reset": lambda: issue_reset(client, headers, student_id),
        "deactivate": lambda: deactivate(client, headers, student_id),
    }
    response = await requests[operation]()
    assert response.status_code == 503, response.text
    student = await session.get(User, student_id)
    assert student.role == UserRole.STUDENT and student.deactivated_at is None
    assert student.auth_version == 0 and student.password_reset_token_hash is None
    assert student.password_reset_issued_at is None
    assert (await session.get(SupervisorProfile, supervisor_id)).max_teams == 0
    assert await session.get(SupervisorProfile, student_id) is None
    assert await session.scalar(select(func.count()).select_from(User)) == 3
    assert (await client.get(AUDIT, headers=headers)).json() == {
        "items": [],
        "next_before_id": None,
    }


@pytest.mark.asyncio
async def test_concurrent_quota_updates_record_actual_previous_value(
    concurrent_workflow,
):
    client, data, sessions = concurrent_workflow
    supervisor_id = data["supervisors"][0]
    admin = data["admin_headers"]
    responses = await compete(
        sessions,
        select(SupervisorProfile).where(SupervisorProfile.user_id == supervisor_id),
        [
            lambda: set_quota(client, admin, supervisor_id, 2),
            lambda: set_quota(client, admin, supervisor_id, 3),
        ],
        ordered=True,
    )
    assert [r.status_code for r in responses] == [200, 200]
    events = (await client.get(AUDIT, headers=admin)).json()["items"]
    assert [event["details"] for event in events] == [
        {"previous_max_teams": 2, "new_max_teams": 3},
        {"previous_max_teams": 1, "new_max_teams": 2},
    ]
