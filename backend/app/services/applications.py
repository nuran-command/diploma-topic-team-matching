from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import Application, StudentProfile, SupervisorProfile, Team, TeamMember, Topic, User
from app.models.enums import ApplicationStatus, InvitationStatus, TeamStatus, TopicStatus, UserRole
from app.schemas.workflow import ApplicantMember, ApplicationOut, ApplicationPage, ApplicationTeamOut
from app.services.profiles import profile_query, profile_views
from app.services.application_snapshots import capture_snapshot
from app.schemas.workflow import ApplicationSnapshotOut
from app.services.teams import require_forming
from app.services.workflow import accessible_teams, locked_team, require_leader, student_profile, validate_team_program, workflow_transaction


def application_query():
    return select(Application.id, Application.team_id, Team.name.label("team_name"), Application.topic_id, Topic.title.label("topic_title"), Topic.supervisor_id, Application.justification, Application.status, Application.feedback, Application.submitted_at, Application.decided_at).join(Team, Team.id == Application.team_id).join(Topic, Topic.id == Application.topic_id)


async def application_view(session, application_id):
    row = (await session.execute(application_query().where(Application.id == application_id))).mappings().one()
    return ApplicationOut(**row)


async def visible_applications(session, user):
    query = application_query()
    if user.role == UserRole.SUPERVISOR:
        return query.where(Topic.supervisor_id == user.id)
    profile = await student_profile(session, user.id)
    return query.where(Application.team_id.in_(accessible_teams(profile.id)))


async def list_applications(session, user, status, offset, limit):
    query = await visible_applications(session, user)
    if status is not None:
        query = query.where(Application.status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(Application.id).offset(offset).limit(limit))).mappings()
    return ApplicationPage(items=list(rows), total=total, offset=offset, limit=limit)


async def get_application(session, user, application_id):
    query = await visible_applications(session, user)
    row = (await session.execute(query.where(Application.id == application_id))).mappings().one_or_none()
    if row is None:
        exists = await session.get(Application, application_id)
        raise HTTPException(status_code=403 if exists else 404, detail="Application is not accessible" if exists else "Application not found")
    return ApplicationOut(**row)


async def get_application_snapshot(session, user, application_id):
    await get_application(session, user, application_id)
    snapshot = await session.scalar(select(Application.submission_snapshot).where(Application.id == application_id))
    return ApplicationSnapshotOut(application_id=application_id, snapshot=snapshot)


async def get_application_team(session, user, application_id):
    if user.role != UserRole.SUPERVISOR:
        raise HTTPException(status_code=403, detail="Only the topic supervisor can review the applicant team")
    application = await get_application(session, user, application_id)
    team, leader_user_id = (await session.execute(select(Team, StudentProfile.user_id).join(StudentProfile, StudentProfile.id == Team.leader_id).where(Team.id == application.team_id))).one()
    query = (
        profile_query()
        .add_columns(TeamMember.role_in_team)
        .join(TeamMember, TeamMember.profile_id == StudentProfile.id)
        .where(TeamMember.team_id == team.id, TeamMember.invitation_status == InvitationStatus.ACCEPTED)
        .order_by(StudentProfile.user_id)
    )
    rows = (await session.execute(query)).all()
    profiles = await profile_views(session, [(profile, name) for profile, name, role in rows])
    members = [ApplicantMember(profile=profile, role_in_team=row[2], is_leader=row[0].id == team.leader_id) for profile, row in zip(profiles, rows)]
    return ApplicationTeamOut(application_id=application.id, team_id=team.id, team_name=team.name, status=team.status, max_team_size=team.max_team_size, leader_user_id=leader_user_id, members=members)


async def locked_topic(session, topic_id):
    topic = await session.scalar(select(Topic).where(Topic.id == topic_id).with_for_update().execution_options(populate_existing=True))
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found")
    return topic


async def validate_roster(session, team, topic):
    await validate_team_program(session, team)
    rows = (await session.execute(select(TeamMember.profile_id, User.role).join(StudentProfile, StudentProfile.id == TeamMember.profile_id).join(User, User.id == StudentProfile.user_id).where(TeamMember.team_id == team.id, TeamMember.invitation_status == InvitationStatus.ACCEPTED))).all()
    if not rows or team.leader_id not in {row.profile_id for row in rows} or any(row.role != UserRole.STUDENT for row in rows):
        raise HTTPException(status_code=409, detail="Team requires a valid accepted student roster including its leader")
    if len(rows) > min(team.max_team_size, topic.max_team_size):
        raise HTTPException(status_code=409, detail="Accepted roster exceeds team or topic capacity")


@workflow_transaction
async def submit_application(session, user_id, team_id, data):
    profile = await student_profile(session, user_id)
    team = await locked_team(session, team_id)
    await require_leader(session, team, profile.id)
    require_forming(team)
    topic = await locked_topic(session, data.topic_id)
    if topic.status != TopicStatus.AVAILABLE:
        raise HTTPException(status_code=409, detail="Topic is not available")
    if await session.scalar(select(User.id).where(User.id == topic.supervisor_id, User.role == UserRole.SUPERVISOR)) is None:
        raise HTTPException(status_code=409, detail="Topic supervisor is not available")
    await validate_roster(session, team, topic)
    if await session.scalar(select(Application.id).where(Application.team_id == team.id, Application.status.in_([ApplicationStatus.PENDING, ApplicationStatus.APPROVED])).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="Team already has an active application")
    application = Application(team_id=team.id, topic_id=topic.id, justification=data.justification)
    application.submission_snapshot = await capture_snapshot(session, team.id, topic.id)
    session.add(application)
    team.status = TeamStatus.LOCKED
    await session.flush()
    return await application_view(session, application.id)


@workflow_transaction
async def withdraw_application(session, user_id, application_id):
    team_id = await session.scalar(
        select(Application.team_id).where(Application.id == application_id)
    )
    if team_id is None:
        raise HTTPException(status_code=404, detail="Application not found")
    profile = await student_profile(session, user_id)
    team = await locked_team(session, team_id)
    await require_leader(session, team, profile.id)
    application = await session.scalar(
        select(Application)
        .where(Application.id == application_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if application.status != ApplicationStatus.PENDING or team.status != TeamStatus.LOCKED:
        raise HTTPException(status_code=409, detail="Application is not pending or team is not locked")
    application.status = ApplicationStatus.WITHDRAWN
    application.decided_at = max(datetime.now(timezone.utc), application.submitted_at)
    team.status = TeamStatus.FORMING
    await session.flush()
    return await application_view(session, application.id)


@workflow_transaction
async def decide_application(session, supervisor_id, application_id, approve, feedback):
    reference = (await session.execute(select(Application.team_id, Application.topic_id).where(Application.id == application_id))).one_or_none()
    if reference is None:
        raise HTTPException(status_code=404, detail="Application not found")
    quota = await session.scalar(select(SupervisorProfile).where(SupervisorProfile.user_id == supervisor_id).with_for_update().execution_options(populate_existing=True))
    if quota is None:
        raise HTTPException(status_code=403, detail="Supervisor profile is required")
    team = await locked_team(session, reference.team_id)
    topic = await locked_topic(session, reference.topic_id)
    application = await session.scalar(select(Application).where(Application.id == application_id).with_for_update().execution_options(populate_existing=True))
    if topic.supervisor_id != supervisor_id:
        raise HTTPException(status_code=403, detail="Only the topic supervisor can decide this application")
    if application.status != ApplicationStatus.PENDING or team.status != TeamStatus.LOCKED:
        raise HTTPException(status_code=409, detail="Application is not pending or team is not locked")
    if approve:
        if topic.status != TopicStatus.AVAILABLE:
            raise HTTPException(status_code=409, detail="Topic is not available")
        await validate_roster(session, team, topic)
        count = await session.scalar(select(func.count()).select_from(Application).join(Topic, Topic.id == Application.topic_id).where(Topic.supervisor_id == supervisor_id, Application.status == ApplicationStatus.APPROVED))
        if count >= quota.max_teams:
            raise HTTPException(status_code=409, detail="Supervisor quota is exhausted")
        allocated = await session.scalar(select(Application.id).where(Application.status == ApplicationStatus.APPROVED, (Application.team_id == team.id) | (Application.topic_id == topic.id)).limit(1))
        if allocated is not None:
            raise HTTPException(status_code=409, detail="Team or topic is already allocated")
        topic.status = TopicStatus.ALLOCATED
        team.status = TeamStatus.APPROVED
        application.status = ApplicationStatus.APPROVED
    else:
        if not feedback or not feedback.strip():
            raise HTTPException(status_code=422, detail="Rejection feedback is required")
        team.status = TeamStatus.FORMING
        application.status = ApplicationStatus.REJECTED
    application.feedback = feedback
    application.decided_at = max(datetime.now(timezone.utc), application.submitted_at)
    await session.flush()
    return await application_view(session, application.id)
