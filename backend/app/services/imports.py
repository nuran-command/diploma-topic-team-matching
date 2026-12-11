import csv
from collections import defaultdict
from io import StringIO

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select

from app.models import StudentProfile, StudyProgram, User
from app.models.enums import UserRole
from app.schemas.imports import ImportIssue, ImportPreview, ImportRow, StudentImport, SupervisorImport

MAX_CSV_BYTES = 1024 * 1024
MAX_CSV_ROWS = 500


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
