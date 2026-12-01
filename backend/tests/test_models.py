import os
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.models import Application, Interest, Skill, StudentInterest, StudentProfile, StudentSkill, SupervisorProfile, Team, TeamMember, Topic, TopicInterest, TopicPrerequisite, TopicRole, User
from app.models.enums import ApplicationStatus, DevelopmentRole, InvitationStatus, UserRole

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def session():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a migrated PostgreSQL test database")
    parsed = make_url(url)
    if parsed.drivername != "postgresql+asyncpg" or not (parsed.database or "").endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must use asyncpg and a database ending in _test")
    engine = create_async_engine(url, poolclass=NullPool, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            async with AsyncSession(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False) as value:
                yield value
            await transaction.rollback()
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def records(session):
    supervisor = User(email="supervisor@astanait.edu.kz", hashed_password="test-hash", role=UserRole.SUPERVISOR, full_name="Supervisor")
    student = User(email="student@astanait.edu.kz", hashed_password="test-hash", role=UserRole.STUDENT, full_name="Student")
    session.add_all([supervisor, student])
    await session.flush()
    quota = SupervisorProfile(user_id=supervisor.id)
    profile = StudentProfile(user_id=student.id, student_id="SE-2402-01", primary_role=DevelopmentRole.BACKEND)
    session.add_all([quota, profile])
    await session.flush()
    topic = Topic(supervisor_id=supervisor.id, title="Matching platform", description="Topic selection", expected_deliverables="API and report")
    team = Team(name="Diploma team", leader_id=profile.id)
    session.add_all([topic, team])
    await session.flush()
    return {"supervisor": supervisor, "student": student, "quota": quota, "profile": profile, "topic": topic, "team": team}


async def test_catalog_and_profile_round_trip(session, records):
    skill = Skill(name="Python", category="Backend")
    interest = Interest(name="Education")
    session.add_all([skill, interest])
    await session.flush()
    profile_id, topic_id = records["profile"].id, records["topic"].id
    session.add_all([
        StudentSkill(profile_id=profile_id, skill_id=skill.id, proficiency_level=4),
        StudentInterest(profile_id=profile_id, interest_id=interest.id),
        TopicPrerequisite(topic_id=topic_id, skill_id=skill.id, min_proficiency=3),
        TopicInterest(topic_id=topic_id, interest_id=interest.id),
        TopicRole(topic_id=topic_id, role=DevelopmentRole.BACKEND),
    ])
    await session.flush()
    assert await session.scalar(select(StudentSkill.proficiency_level)) == 4
    assert await session.scalar(select(TopicPrerequisite.min_proficiency)) == 3
    assert await session.scalar(select(TopicRole.role)) == DevelopmentRole.BACKEND
    assert await session.scalar(select(StudentInterest.interest_id)) == interest.id
    assert await session.scalar(select(TopicInterest.interest_id)) == interest.id
    assert records["quota"].max_teams == 0
    assert records["topic"].max_team_size == records["team"].max_team_size == 3
    assert records["student"].created_at.tzinfo is not None


async def test_email_unique_ignores_case(session, records):
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(insert(User).values(email="STUDENT@ASTANAIT.EDU.KZ", hashed_password="hash", role=UserRole.STUDENT, full_name="Duplicate"))


@pytest.mark.parametrize("model", [Skill, Interest])
async def test_catalog_names_unique_ignore_case(session, model):
    values = {"name": "Python"}
    if model is Skill:
        values["category"] = "Backend"
    await session.execute(insert(model).values(**values))
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(insert(model).values(**{**values, "name": "PYTHON"}))


@pytest.mark.parametrize("column", ["user_id", "student_id"])
async def test_student_profile_unique_keys(session, records, column):
    second = User(email="second@astanait.edu.kz", hashed_password="hash", role=UserRole.STUDENT, full_name="Second")
    session.add(second)
    await session.flush()
    values = {"user_id": second.id, "student_id": "SECOND", "primary_role": DevelopmentRole.FRONTEND}
    values[column] = getattr(records["profile"], column)
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(insert(StudentProfile).values(**values))


@pytest.mark.parametrize("statement", [
    "UPDATE users SET role = 'UNKNOWN'",
    "UPDATE users SET email = ' padded@example.com '",
    "UPDATE supervisor_profiles SET max_teams = -1",
    "UPDATE student_profiles SET primary_role = 'UNKNOWN'",
    "UPDATE topics SET status = 'UNKNOWN'",
    "UPDATE topics SET max_team_size = 1",
    "UPDATE teams SET max_team_size = 1",
    "UPDATE teams SET status = 'UNKNOWN'",
])
async def test_database_rejects_invalid_values(session, records, statement):
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(text(statement))


async def test_foreign_keys_reject_unknown_supervisor(session):
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(insert(Topic).values(supervisor_id=2147483647, title="Orphan", description="Test", expected_deliverables="Test"))


@pytest.mark.parametrize("level", [0, 6])
async def test_proficiency_bounds(session, records, level):
    skill = Skill(name="Python", category="Backend")
    session.add(skill)
    await session.flush()
    for model, owner, field in (
        (StudentSkill, {"profile_id": records["profile"].id}, "proficiency_level"),
        (TopicPrerequisite, {"topic_id": records["topic"].id}, "min_proficiency"),
    ):
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                await session.execute(insert(model).values(**owner, skill_id=skill.id, **{field: level}))


async def test_one_accepted_team_per_student(session, records):
    second_team = Team(name="Second team", leader_id=records["profile"].id)
    session.add(second_team)
    await session.flush()
    base = {"profile_id": records["profile"].id, "role_in_team": DevelopmentRole.BACKEND}
    await session.execute(insert(TeamMember).values(**base, team_id=records["team"].id, invitation_status=InvitationStatus.ACCEPTED))
    await session.execute(insert(TeamMember).values(**base, team_id=second_team.id, invitation_status=InvitationStatus.INVITED))
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(text("UPDATE team_members SET invitation_status = 'ACCEPTED' WHERE team_id = :team_id"), {"team_id": second_team.id})


async def test_one_pending_application_per_team(session, records):
    other = Topic(supervisor_id=records["supervisor"].id, title="Other topic", description="Test", expected_deliverables="Test")
    session.add(other)
    await session.flush()
    await session.execute(insert(Application).values(team_id=records["team"].id, topic_id=records["topic"].id, justification="First choice"))
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(insert(Application).values(team_id=records["team"].id, topic_id=other.id, justification="Second choice"))


@pytest.mark.parametrize("shared", ["team", "topic"])
async def test_approved_allocation_is_unique(session, records, shared):
    other_team = Team(name="Other team", leader_id=records["profile"].id)
    other_topic = Topic(supervisor_id=records["supervisor"].id, title="Other topic", description="Test", expected_deliverables="Test")
    session.add_all([other_team, other_topic])
    await session.flush()
    decision = datetime.now(timezone.utc)
    values = {"status": ApplicationStatus.APPROVED, "justification": "Approved project", "submitted_at": decision, "decided_at": decision}
    await session.execute(insert(Application).values(**values, team_id=records["team"].id, topic_id=records["topic"].id))
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(insert(Application).values(
                **values,
                team_id=records["team"].id if shared == "team" else other_team.id,
                topic_id=records["topic"].id if shared == "topic" else other_topic.id,
            ))


@pytest.mark.parametrize("status,feedback,decided", [
    (ApplicationStatus.REJECTED, None, "valid"),
    (ApplicationStatus.REJECTED, " ", "valid"),
    (ApplicationStatus.APPROVED, None, None),
    (ApplicationStatus.APPROVED, None, "before"),
    (ApplicationStatus.PENDING, None, "valid"),
])
async def test_application_decision_integrity(session, records, status, feedback, decided):
    submitted = datetime.now(timezone.utc)
    decided_at = None if decided is None else submitted - timedelta(seconds=1) if decided == "before" else submitted
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(insert(Application).values(
                team_id=records["team"].id, topic_id=records["topic"].id, justification="Test application",
                status=status, feedback=feedback, submitted_at=submitted, decided_at=decided_at,
            ))


async def test_rejected_application_allows_resubmission(session, records):
    values = {"team_id": records["team"].id, "topic_id": records["topic"].id, "justification": "Test application"}
    now = datetime.now(timezone.utc)
    await session.execute(insert(Application).values(**values, status=ApplicationStatus.REJECTED, feedback="Revise scope", submitted_at=now, decided_at=now))
    await session.execute(insert(Application).values(**values, status=ApplicationStatus.PENDING))
    assert len(list(await session.scalars(select(Application.id)))) == 2
