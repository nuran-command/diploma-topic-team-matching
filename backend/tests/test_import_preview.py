import csv
from io import StringIO

import pytest
import pytest_asyncio
from sqlalchemy import event, func, select

from app.models import Base, StudentProfile, StudyProgram, User
from app.models.enums import DevelopmentRole, UserRole
from tests.helpers import authorization

STUDENT_HEADERS = ["email", "full_name", "student_id", "program_code", "primary_role"]
SUPERVISOR_HEADERS = ["email", "full_name", "department"]
PATH = "/api/v1/admin/imports/preview"


def csv_body(rows, headers=STUDENT_HEADERS):
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


async def preview(client, headers, body, role="STUDENT"):
    return await client.post(PATH, params={"role": role}, content=body, headers={**headers, "Content-Type": "text/csv; charset=utf-8"})


@pytest_asyncio.fixture
async def import_data(session, actors):
    program = StudyProgram(code="SE", name="Software Engineering")
    session.add(program)
    await session.flush()
    session.add(StudentProfile(user_id=actors[UserRole.STUDENT].id, student_id="SE-existing", program_id=program.id, primary_role=DevelopmentRole.BACKEND))
    await session.commit()
    return {"headers": authorization(actors[UserRole.DEPARTMENT_ADMIN]), "actors": actors}


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [None, *UserRole])
async def test_preview_access(client, import_data, role):
    headers = authorization(import_data["actors"][role]) if role else {}
    response = await preview(client, headers, csv_body([["new@astanait.edu.kz", "Student", "SE-new", "SE", "BACKEND"]]))
    assert response.status_code == (401 if role is None else 200 if role == UserRole.DEPARTMENT_ADMIN else 403)


@pytest.mark.asyncio
async def test_student_normalization_bom_quoted_fields_and_unicode(client, import_data):
    body = csv_body([[" NEW@ASTANAIT.EDU.KZ ", " Жанабаев, Нурдан ", " SE-2402-01 ", " se ", "BACKEND"], ["other@astanait.edu.kz", "Ерасыл\nГазиз", "SE-02", "SE", "FRONTEND"]])
    response = await preview(client, import_data["headers"], b"\xef\xbb\xbf" + body)
    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "STUDENT" and data["persisted"] is False and data["can_import"] is True
    assert (data["total_rows"], data["valid_rows"], data["invalid_rows"]) == (2, 2, 0)
    assert data["rows"][0] == {"row_number": 2, "valid": True, "errors": [], "data": {"email": "new@astanait.edu.kz", "full_name": "Жанабаев, Нурдан", "student_id": "SE-2402-01", "program_code": "SE", "primary_role": "BACKEND"}}
    assert data["rows"][1]["row_number"] == 4
    assert data["rows"][1]["data"]["full_name"] == "Ерасыл\nГазиз"


@pytest.mark.asyncio
@pytest.mark.parametrize("include_department", [False, True])
async def test_supervisor_preview(client, import_data, include_department):
    headers = SUPERVISOR_HEADERS if include_department else SUPERVISOR_HEADERS[:2]
    values = ["teacher@astanait.edu.kz", "Supervisor"] + ([" Software Engineering "] if include_department else [])
    response = await preview(client, import_data["headers"], csv_body([values], headers), "SUPERVISOR")
    assert response.status_code == 200 and response.json()["can_import"] is True
    record = response.json()["rows"][0]["data"]
    assert record["department"] == ("Software Engineering" if include_department else None)
    assert "student_id" not in record


@pytest.mark.asyncio
async def test_duplicate_and_existing_identifiers_mark_all_rows(client, import_data):
    body = csv_body([["NEW@astanait.edu.kz", "First", "SE-new", "SE", "BACKEND"], ["new@astanait.edu.kz", "Second", "SE-new", "SE", "FRONTEND"], ["STUDENT@astanait.edu.kz", "Existing", "SE-existing", "SE", "ML"]])
    data = (await preview(client, import_data["headers"], body)).json()
    assert data["valid_rows"] == 0 and data["invalid_rows"] == 3 and data["can_import"] is False
    for row in data["rows"][:2]:
        assert {(error["field"], error["code"]) for error in row["errors"]} == {("email", "duplicate_in_file"), ("student_id", "duplicate_in_file")}
    assert {(error["field"], error["code"]) for error in data["rows"][2]["errors"]} == {("email", "already_exists"), ("student_id", "already_exists")}


@pytest.mark.asyncio
async def test_existing_staff_email_blocks_supervisor_creation(client, import_data):
    body = csv_body([["department_admin@astanait.edu.kz", "Existing admin", ""]], SUPERVISOR_HEADERS)
    data = (await preview(client, import_data["headers"], body, "SUPERVISOR")).json()
    assert data["invalid_rows"] == 1
    assert data["rows"][0]["errors"][0]["code"] == "already_exists"
    assert data["rows"][0]["data"]["department"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [("email", "invalid"), ("email", "user@gmail.com"), ("full_name", " "), ("full_name", "n" * 201), ("student_id", ""), ("student_id", "x" * 101), ("program_code", "UNKNOWN"), ("program_code", "bad code"), ("primary_role", "ADMIN"), ("primary_role", "")])
async def test_invalid_row_fields(client, import_data, field, value):
    row = dict(zip(STUDENT_HEADERS, ["student-new@astanait.edu.kz", "Student", "SE-new", "SE", "BACKEND"]))
    row[field] = value
    response = await preview(client, import_data["headers"], csv_body([list(row.values())]))
    assert response.status_code == 200
    data = response.json()
    assert data["invalid_rows"] == 1 and data["valid_rows"] == 0 and data["can_import"] is False
    assert field in {error["field"] for error in data["rows"][0]["errors"]}


@pytest.mark.asyncio
async def test_mixed_valid_and_invalid_rows_with_blank_lines(client, import_data):
    body = csv_body([["ok@astanait.edu.kz", "Student", "SE-new", "SE", "BACKEND"], [], ["too", "few"], ["too", "many", "fields", "in", "this", "row"]])
    data = (await preview(client, import_data["headers"], body)).json()
    assert (data["total_rows"], data["valid_rows"], data["invalid_rows"]) == (3, 1, 2)
    assert [row["row_number"] for row in data["rows"]] == [2, 4, 5]
    assert all(row["errors"][0]["code"] == "column_count" for row in data["rows"][1:])


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [b"", b"email,full_name\n", b"email;full_name;student_id;program_code;primary_role\n", b"email,email,full_name,student_id,program_code,primary_role\n", b"email,full_name,student_id,program_code,primary_role,password\n", b"email,full_name,student_id,program_code,primary_role\n", b"email,full_name,student_id,program_code,primary_role\n\"unterminated", b"\xff", b"\x00", b"email,full_name,student_id,program_code,primary_role\n" + b"x" * 131073])
async def test_invalid_csv_files(client, import_data, body):
    response = await preview(client, import_data["headers"], body)
    assert response.status_code == 422 and isinstance(response.json()["detail"], str)


@pytest.mark.asyncio
@pytest.mark.parametrize("content_type", ["application/json", "multipart/form-data", "text/plain", ""])
async def test_content_type(client, import_data, content_type):
    response = await client.post(PATH + "?role=STUDENT", content=b"CSV", headers={**import_data["headers"], "Content-Type": content_type})
    assert response.status_code == 415


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["", "?role=DEPARTMENT_ADMIN", "?role=student", "?role=unknown"])
async def test_import_role_validation(client, import_data, query):
    response = await client.post(PATH + query, content=b"CSV", headers={**import_data["headers"], "Content-Type": "text/csv"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_byte_limit_does_not_trust_content_length(client, import_data):
    async def chunks():
        yield b"x" * (1024 * 1024)
        yield b"x"

    response = await client.post(PATH + "?role=STUDENT", content=chunks(), headers={**import_data["headers"], "Content-Type": "text/csv", "Content-Length": "1"})
    assert response.status_code == 413


@pytest.mark.asyncio
async def test_500_record_limit_and_batched_database_reads(client, session, import_data):
    rows = [[f"student-{index}@astanait.edu.kz", "Student", f"SE-{index}", "SE", "BACKEND"] for index in range(501)]
    statements, counts = [], []
    connection = await session.connection()

    def count_selects(connection, cursor, statement, *args):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(connection.sync_connection, "after_cursor_execute", count_selects)
    try:
        for count in (1, 500):
            statements.clear()
            response = await preview(client, import_data["headers"], csv_body(rows[:count]))
            assert response.status_code == 200 and response.json()["valid_rows"] == count
            counts.append(len(statements))
        assert counts[0] == counts[1] and max(counts) <= 4
        assert (await preview(client, import_data["headers"], csv_body(rows))).status_code == 413
    finally:
        event.remove(connection.sync_connection, "after_cursor_execute", count_selects)


@pytest.mark.asyncio
async def test_preview_is_repeatable_and_never_writes(client, session, import_data):
    before = {name: await session.scalar(select(func.count()).select_from(table)) for name, table in Base.metadata.tables.items()}
    connection = await session.connection()
    statements = []

    def record_statements(connection, cursor, statement, *args):
        statements.append(statement.lstrip().split()[0].upper())

    event.listen(connection.sync_connection, "after_cursor_execute", record_statements)
    try:
        body = csv_body([["new@astanait.edu.kz", "New student", "SE-new", "SE", "BACKEND"]])
        first = await preview(client, import_data["headers"], body)
        second = await preview(client, import_data["headers"], body)
        assert first.status_code == 200 and second.status_code == 200
        assert {key: value for key, value in first.json().items() if key != "confirmation_token"} == {key: value for key, value in second.json().items() if key != "confirmation_token"}
        assert first.json()["confirmation_token"] and second.json()["confirmation_token"]
        assert first.json()["persisted"] is False
        assert (await preview(client, import_data["headers"], csv_body([["new-teacher@astanait.edu.kz", "New teacher", "SE"]], SUPERVISOR_HEADERS), "SUPERVISOR")).status_code == 200
    finally:
        event.remove(connection.sync_connection, "after_cursor_execute", record_statements)
    assert set(statements) <= {"SELECT"}
    after = {name: await session.scalar(select(func.count()).select_from(table)) for name, table in Base.metadata.tables.items()}
    assert before == after
    assert await session.scalar(select(User.id).where(User.email == "new@astanait.edu.kz")) is None
