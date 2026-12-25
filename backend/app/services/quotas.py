from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Application, StudentProfile, SupervisorProfile, Team, TeamMember, Topic, User
from app.models.enums import AdminAuditAction, ApplicationStatus, InvitationStatus, TopicStatus, UserRole
from app.schemas.quotas import AllocationStatistics, SupervisorOverview
from app.services.admin_audit import record_admin_action
from app.services.roles import verify_administrator
from app.services.workflow import workflow_transaction


def supervisor_quota_query():
    load = (
        select(
            Topic.supervisor_id,
            func.count(func.distinct(Topic.id)).label("topics_count"),
            func.count(Application.id).filter(Application.status == ApplicationStatus.APPROVED).label("approved_teams"),
            func.count(Application.id).filter(Application.status == ApplicationStatus.PENDING).label("pending_applications"),
        )
        .outerjoin(Application, Application.topic_id == Topic.id)
        .group_by(Topic.supervisor_id)
        .subquery()
    )
    approved = func.coalesce(load.c.approved_teams, 0)
    return (
        select(
            SupervisorProfile.user_id.label("supervisor_id"),
            User.full_name,
            SupervisorProfile.max_teams,
            approved.label("approved_teams"),
            func.greatest(SupervisorProfile.max_teams - approved, 0).label("remaining_teams"),
            func.coalesce(load.c.pending_applications, 0).label("pending_applications"),
            func.coalesce(load.c.topics_count, 0).label("topics_count"),
        )
        .join(User, User.id == SupervisorProfile.user_id)
        .outerjoin(load, load.c.supervisor_id == SupervisorProfile.user_id)
        .where(User.role == UserRole.SUPERVISOR)
    )


async def list_supervisors(session: AsyncSession) -> list[SupervisorOverview]:
    rows = (await session.execute(supervisor_quota_query().order_by(SupervisorProfile.user_id))).mappings()
    return [SupervisorOverview(**row) for row in rows]


async def get_quota(session: AsyncSession, supervisor_id: int) -> SupervisorOverview:
    row = (await session.execute(supervisor_quota_query().where(SupervisorProfile.user_id == supervisor_id))).mappings().one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Supervisor not found")
    return SupervisorOverview(**row)


async def lock_supervisor_account(session: AsyncSession, user_id: int):
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update(read=True).execution_options(populate_existing=True))
    if user is None or user.role != UserRole.SUPERVISOR:
        raise HTTPException(status_code=403, detail="Only supervisors can manage topics")
    profile = await session.scalar(select(SupervisorProfile).where(SupervisorProfile.user_id == user_id).with_for_update(read=True, key_share=True))
    if profile is None:
        raise HTTPException(status_code=409, detail="Supervisor quota profile is missing")


@workflow_transaction
async def set_quota(session: AsyncSession, actor_id: int, supervisor_id: int, max_teams: int) -> SupervisorOverview:
    users = list(await session.scalars(select(User).where(User.id.in_([actor_id, supervisor_id])).order_by(User.id).with_for_update(read=True).execution_options(populate_existing=True)))
    await verify_administrator(session, actor_id)
    supervisor = next((user for user in users if user.id == supervisor_id and user.role == UserRole.SUPERVISOR), None)
    if supervisor is None:
        raise HTTPException(status_code=404, detail="Supervisor not found")
    profile = await session.scalar(select(SupervisorProfile).where(SupervisorProfile.user_id == supervisor_id).with_for_update().execution_options(populate_existing=True))
    if profile is None:
        raise HTTPException(status_code=404, detail="Supervisor not found")
    approved = await session.scalar(select(func.count(Application.id)).join(Topic, Topic.id == Application.topic_id).where(Topic.supervisor_id == supervisor_id, Application.status == ApplicationStatus.APPROVED))
    if max_teams < approved:
        raise HTTPException(status_code=409, detail="Quota cannot be below the number of approved teams")
    if profile.max_teams != max_teams:
        record_admin_action(
            session, actor_id, AdminAuditAction.QUOTA_CHANGED, target_user_id=supervisor_id,
            details={"previous_max_teams": profile.max_teams, "new_max_teams": max_teams},
        )
        profile.max_teams = max_teams
        await session.flush()
    return await get_quota(session, supervisor_id)


async def allocation_statistics(session: AsyncSession) -> AllocationStatistics:
    quotas = supervisor_quota_query().subquery()
    totals = select(
        func.count().label("total_supervisors"),
        func.coalesce(func.sum(quotas.c.max_teams), 0).label("total_supervisor_capacity"),
        func.coalesce(func.sum(quotas.c.remaining_teams), 0).label("remaining_supervisor_capacity"),
        func.count().filter(quotas.c.remaining_teams == 0).label("supervisors_at_capacity"),
    ).select_from(quotas).subquery()
    students_in_teams = select(func.count(func.distinct(StudentProfile.user_id))).join(User, User.id == StudentProfile.user_id).join(TeamMember, TeamMember.profile_id == StudentProfile.id).where(User.role == UserRole.STUDENT, TeamMember.invitation_status == InvitationStatus.ACCEPTED)
    allocated_students = students_in_teams.join(Application, Application.team_id == TeamMember.team_id).where(Application.status == ApplicationStatus.APPROVED)
    query = select(
        select(func.count()).select_from(User).where(User.role == UserRole.STUDENT).scalar_subquery().label("total_students"),
        select(func.count()).select_from(Team).scalar_subquery().label("total_teams"),
        select(func.count()).select_from(Application).where(Application.status == ApplicationStatus.APPROVED).scalar_subquery().label("approved_teams"),
        select(func.count()).select_from(Application).where(Application.status == ApplicationStatus.PENDING).scalar_subquery().label("pending_applications"),
        students_in_teams.scalar_subquery().label("students_in_teams"),
        allocated_students.scalar_subquery().label("allocated_students"),
        select(func.count()).select_from(Topic).scalar_subquery().label("total_topics"),
        select(func.count()).select_from(Topic).where(Topic.status == TopicStatus.AVAILABLE).scalar_subquery().label("available_topics"),
        select(func.count()).select_from(Topic).where(Topic.status == TopicStatus.ALLOCATED).scalar_subquery().label("allocated_topics"),
        select(func.count()).select_from(Topic).where(Topic.status == TopicStatus.ARCHIVED).scalar_subquery().label("archived_topics"),
        totals,
    )
    values = dict((await session.execute(query)).mappings().one())
    values["students_without_team"] = values["total_students"] - values["students_in_teams"]
    values["unallocated_students"] = values["total_students"] - values["allocated_students"]
    values["allocation_percentage"] = round(100 * values["allocated_students"] / values["total_students"], 2) if values["total_students"] else 0
    return AllocationStatistics(**values)
