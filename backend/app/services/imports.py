import csv
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import StringIO

import jwt
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import PENDING_ACTIVATION_PASSWORD, signing_key
from app.models import StudentProfile, StudyProgram, SupervisorProfile, User
from app.models.enums import AdminAuditAction, UserRole
from app.schemas.auth import UserOut
from app.schemas.imports import ImportIssue, ImportPreview, ImportResult, ImportRow, StudentImport, SupervisorImport
from app.services.admin_audit import record_admin_action
from app.services.roles import lock_role_management, verify_administrator
from app.services.workflow import workflow_transaction

MAX_CSV_BYTES = 1024 * 1024
MAX_CSV_ROWS = 500


def create_confirmation_token(content, role, actor_id):
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(actor_id), "iat": now, "exp": now + timedelta(minutes=15), "iss": settings.JWT_ISSUER, "aud": "diploma-csv-import", "token_type": "csv_import", "role": role.value, "digest": sha256(content).hexdigest()}, signing_key(), algorithm="HS256")


def verify_confirmation_token(token, content, role, actor_id):
    try:
        claims = jwt.decode(token, signing_key(), algorithms=["HS256"], issuer=settings.JWT_ISSUER, audience="diploma-csv-import", options={"require": ["sub", "iat", "exp", "token_type", "role", "digest"]})
        if claims["sub"] != str(actor_id) or claims["token_type"] != "csv_import" or claims["role"] != role.value or claims["digest"] != sha256(content).hexdigest():
            raise jwt.InvalidTokenError("Import preview does not match")
    except (jwt.InvalidTokenError, TypeError, ValueError):
        raise HTTPException(status_code=409, detail="Import preview expired or does not match; preview the CSV again")


def issue(field, code, message):
    return ImportIssue(field=field, code=code, message=message)


def parse_csv(content, role):
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV must not exceed 1 MiB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="CSV must use UTF-8 encoding")
    if "\x00" in text:
        raise HTTPException(status_code=422, detail="CSV must not contain null bytes")
    schema = StudentImport if role == UserRole.STUDENT else SupervisorImport
    required = {name for name, field in schema.model_fields.items() if field.is_required()}
    reader = csv.reader(StringIO(text, newline=""), strict=True)
    rows, identifiers = [], defaultdict(lambda: defaultdict(list))
    try:
        headers = next(reader, [])
        headers = [header.strip() for header in headers]
        if not headers or len(set(headers)) != len(headers) or not required.issubset(headers) or set(headers) - schema.model_fields.keys():
            raise HTTPException(status_code=422, detail="CSV headers must contain the required fields and no duplicate or unsupported columns")
        for values in reader:
            if not values:
                continue
            if len(rows) >= MAX_CSV_ROWS:
                raise HTTPException(status_code=413, detail="CSV must not exceed 500 records")
            errors, data = [], None
            if len(values) != len(headers):
                errors.append(issue("row", "column_count", "Record does not match the header column count"))
            else:
                raw = {key: value.strip() for key, value in zip(headers, values)}
                if role == UserRole.SUPERVISOR and not raw.get("department"):
                    raw.pop("department", None)
                try:
                    data = schema.model_validate(raw)
                except ValidationError as exception:
                    errors.extend(issue(str(error["loc"][0]), "invalid_value", "Invalid or missing field value") for error in exception.errors())
                for field in ("email", "student_id"):
                    if raw.get(field):
                        value = getattr(data, field) if data else raw[field]
                        key = value.lower() if field == "email" else value
                        identifiers[field][key].append(len(rows))
            rows.append(ImportRow(row_number=reader.line_num, data=data, errors=errors, valid=False))
    except csv.Error:
        raise HTTPException(status_code=422, detail="Malformed CSV or field exceeds the CSV parser limit")
    if not rows:
        raise HTTPException(status_code=422, detail="CSV must contain at least one record")
    return rows, identifiers


async def preview_import(session, content, role):
    rows, identifiers = parse_csv(content, role)
    existing_emails = set(await session.scalars(select(func.lower(User.email)).where(func.lower(User.email).in_(identifiers["email"]))))
    existing_students = set()
    programs = set()
    if role == UserRole.STUDENT:
        existing_students = set(await session.scalars(select(StudentProfile.student_id).where(StudentProfile.student_id.in_(identifiers["student_id"]))))
        codes = {row.data.program_code for row in rows if isinstance(row.data, StudentImport)}
        programs = set(await session.scalars(select(StudyProgram.code).where(StudyProgram.code.in_(codes))))
    for field, existing in (("email", existing_emails), ("student_id", existing_students)):
        for value, indexes in identifiers[field].items():
            for index in indexes:
                if len(indexes) > 1:
                    rows[index].errors.append(issue(field, "duplicate_in_file", "Value occurs more than once in this CSV"))
                if value in existing:
                    rows[index].errors.append(issue(field, "already_exists", "Value is already registered"))
    for row in rows:
        if isinstance(row.data, StudentImport) and row.data.program_code not in programs:
            row.errors.append(issue("program_code", "unknown_program", "Program must already exist in the program catalog"))
        row.valid = not row.errors
    valid = sum(row.valid for row in rows)
    return ImportPreview(role=role, total_rows=len(rows), valid_rows=valid, invalid_rows=len(rows) - valid, can_import=valid == len(rows), rows=rows)


@workflow_transaction
async def confirm_import(session, actor_id, content, role, token):
    verify_confirmation_token(token, content, role, actor_id)
    rows, _ = parse_csv(content, role)
    await lock_role_management(session)
    await verify_administrator(session, actor_id)
    programs = {}
    if role == UserRole.STUDENT:
        codes = {row.data.program_code for row in rows if isinstance(row.data, StudentImport)}
        programs = {program.code: program.id for program in await session.scalars(select(StudyProgram).where(StudyProgram.code.in_(codes)).order_by(StudyProgram.id).with_for_update(read=True))}
    preview = await preview_import(session, content, role)
    if not preview.can_import:
        raise HTTPException(status_code=409, detail={"message": "CSV no longer passes validation; preview it again", "preview": preview.model_dump(mode="json")})
    if role == UserRole.STUDENT and any(row.data.program_code not in programs for row in preview.rows):
        raise HTTPException(status_code=409, detail="Program catalog changed; preview the CSV again")
    users = [User(email=str(row.data.email), full_name=row.data.full_name, role=role, hashed_password=PENDING_ACTIVATION_PASSWORD) for row in preview.rows]
    session.add_all(users)
    await session.flush()
    if role == UserRole.STUDENT:
        session.add_all(StudentProfile(user_id=user.id, student_id=row.data.student_id, program_id=programs[row.data.program_code], primary_role=row.data.primary_role) for user, row in zip(users, preview.rows))
    else:
        session.add_all(SupervisorProfile(user_id=user.id, department=row.data.department, max_teams=0) for user, row in zip(users, preview.rows))
    record_admin_action(
        session, actor_id, AdminAuditAction.CSV_IMPORTED,
        details={"role": role.value, "imported_rows": len(users)},
    )
    await session.flush()
    return ImportResult(role=role, imported_rows=len(users), users=[UserOut.model_validate(user) for user in users])
