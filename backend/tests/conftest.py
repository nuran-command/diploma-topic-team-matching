import os
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

os.environ["SECRET_KEY"] = "jwt-auth-test-key-" * 4
os.environ["UNIVERSITY_EMAIL_DOMAINS"] = '["astanait.edu.kz"]'


@pytest.fixture
def database_url():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a migrated PostgreSQL test database")
    parsed = make_url(url)
    if parsed.drivername != "postgresql+asyncpg" or not (parsed.database or "").endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must use asyncpg and a database ending in _test")
    return url


@pytest_asyncio.fixture
async def session(database_url):
    engine = create_async_engine(database_url, poolclass=NullPool, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            async with AsyncSession(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False) as session:
                yield session
            await transaction.rollback()
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def client(session):
    from app.core.database import get_session
    from app.main import app

    async def override_session():
        yield session

    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as value:
            yield value
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest_asyncio.fixture
async def actors(session):
    from app.models import SupervisorProfile, User
    from app.models.enums import UserRole

    users = {role: User(email=f"{role.value.lower()}@astanait.edu.kz", full_name=role.value, hashed_password="test-hash", role=role) for role in UserRole}
    session.add_all(users.values())
    await session.flush()
    session.add(SupervisorProfile(user_id=users[UserRole.SUPERVISOR].id))
    await session.commit()
    return users


@pytest_asyncio.fixture
async def catalog_items(session):
    from app.models import Interest, Skill

    skills = [Skill(name="Python", category="Backend"), Skill(name="React", category="Frontend")]
    interests = [Interest(name="Data Science"), Interest(name="Web Systems")]
    session.add_all([*skills, *interests])
    await session.commit()
    return {"skills": [item.id for item in skills], "interests": [item.id for item in interests]}


@pytest_asyncio.fixture
async def isolated_sessions(database_url):
    from app.models import Base

    schema = f"api_test_{uuid4().hex}"
    engine = create_async_engine(database_url, poolclass=NullPool, connect_args={"server_settings": {"search_path": schema}}, hide_parameters=True)
    created = False
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            await connection.run_sync(Base.metadata.create_all)
        created = True
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        try:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()
