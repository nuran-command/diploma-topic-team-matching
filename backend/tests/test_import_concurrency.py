import asyncio

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text

from app.models import StudentProfile, StudyProgram, User
from app.models.enums import UserRole
from app.services.roles import lock_role_management
from tests.helpers import authorization
from tests.test_import_confirmation import confirm, confirmation_token, student_csv


@pytest_asyncio.fixture
async def concurrent_import(isolated_sessions):
    from app.core.database import get_session
    from app.main import app

    async with isolated_sessions() as session:
        admin = User(email="admin@astanait.edu.kz", full_name="Admin", role=UserRole.DEPARTMENT_ADMIN, hashed_password="hash")
        program = StudyProgram(code="SE", name="Software Engineering")
        session.add_all([admin, program])
        await session.commit()
        headers, admin_id, program_id = authorization(admin), admin.id, program.id

    async def independent_session():
        async with isolated_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = independent_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, headers, isolated_sessions, admin_id, program_id
    finally:
        app.dependency_overrides.pop(get_session, None)


async def wait_for_import_lock(sessions, pattern, count=1):
    async def observe():
        async with sessions() as session:
            while True:
                await session.execute(text("SELECT pg_stat_clear_snapshot()"))
                blocked = await session.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock' AND query LIKE :pattern"), {"pattern": pattern})
                if blocked >= count:
                    return
                await asyncio.sleep(0.01)
    await asyncio.wait_for(observe(), 5)


@pytest.mark.asyncio
async def test_simultaneous_confirmations_create_one_complete_batch(concurrent_import):
    client, headers, sessions, admin_id, program_id = concurrent_import
    body = student_csv()
    token = await confirmation_token(client, headers, body)
    tasks = []
    try:
        async with sessions() as coordinator:
            await lock_role_management(coordinator)
            tasks = [asyncio.create_task(confirm(client, headers, body, token)) for _ in range(2)]
            await wait_for_import_lock(sessions, "%pg_advisory_xact_lock%", 2)
            await coordinator.commit()
        responses = await asyncio.wait_for(asyncio.gather(*tasks), 10)
        assert sorted(response.status_code for response in responses) == [201, 409]
        async with sessions() as session:
            assert await session.scalar(select(func.count()).select_from(User).where(User.email.like("import-%"))) == 2
            assert await session.scalar(select(func.count()).select_from(StudentProfile)) == 2
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


@pytest.mark.asyncio
async def test_registration_conflict_after_revalidation_rolls_back_batch(concurrent_import):
    client, headers, sessions, admin_id, program_id = concurrent_import
    body = student_csv()
    token = await confirmation_token(client, headers, body)
    task = None
    try:
        async with sessions() as coordinator:
            coordinator.add(User(email="import-1@astanait.edu.kz", full_name="Competing registration", role=UserRole.STUDENT, hashed_password="hash"))
            await coordinator.flush()
            task = asyncio.create_task(confirm(client, headers, body, token))
            await wait_for_import_lock(sessions, "INSERT INTO users%")
            await coordinator.commit()
        assert (await asyncio.wait_for(task, 10)).status_code == 409
        async with sessions() as session:
            assert await session.scalar(select(func.count()).select_from(User).where(User.email.like("import-%"))) == 1
            assert await session.scalar(select(User.id).where(User.email == "import-0@astanait.edu.kz")) is None
            assert await session.scalar(select(func.count()).select_from(StudentProfile)) == 0
    finally:
        if task is not None:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_admin_revocation_while_waiting_prevents_import(concurrent_import):
    client, headers, sessions, admin_id, program_id = concurrent_import
    body = student_csv()
    token = await confirmation_token(client, headers, body)
    task = None
    try:
        async with sessions() as coordinator:
            await lock_role_management(coordinator)
            (await coordinator.get(User, admin_id)).role = UserRole.STUDENT
            await coordinator.flush()
            task = asyncio.create_task(confirm(client, headers, body, token))
            await wait_for_import_lock(sessions, "%pg_advisory_xact_lock%")
            await coordinator.commit()
        assert (await asyncio.wait_for(task, 10)).status_code == 403
        async with sessions() as session:
            assert await session.scalar(select(func.count()).select_from(StudentProfile)) == 0
    finally:
        if task is not None:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_program_rename_while_waiting_requires_new_preview(concurrent_import):
    client, headers, sessions, admin_id, program_id = concurrent_import
    body = student_csv()
    token = await confirmation_token(client, headers, body)
    task = None
    try:
        async with sessions() as coordinator:
            program = await coordinator.scalar(select(StudyProgram).where(StudyProgram.id == program_id).with_for_update())
            program.code = "CS"
            await coordinator.flush()
            task = asyncio.create_task(confirm(client, headers, body, token))
            await wait_for_import_lock(sessions, "%FOR SHARE%")
            await coordinator.commit()
        assert (await asyncio.wait_for(task, 10)).status_code == 409
        async with sessions() as session:
            assert await session.scalar(select(func.count()).select_from(StudentProfile)) == 0
            assert await session.scalar(select(func.count()).select_from(User).where(User.email.like("import-%"))) == 0
    finally:
        if task is not None:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
