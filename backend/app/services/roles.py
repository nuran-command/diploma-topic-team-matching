from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.security import hash_password
from app.models import StudentProfile, SupervisorInterest, SupervisorProfile, Topic, User
from app.models.enums import AdminAuditAction, UserRole
from app.schemas.admin import AccountDeactivationOut, StaffUserCreate
from app.schemas.auth import RegisterRequest
from app.services.admin_audit import record_admin_action
from app.services.workflow import workflow_transaction


async def lock_role_management(session: AsyncSession):
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext('diploma.user_roles'))"))


async def verify_administrator(session: AsyncSession, actor_id: int):
    actor = await session.scalar(select(User).where(User.id == actor_id).execution_options(populate_existing=True))
    if actor is None or actor.deactivated_at is not None or actor.role != UserRole.DEPARTMENT_ADMIN:
        raise HTTPException(status_code=403, detail="Insufficient permissions")


async def ensure_supervisor_profile(session: AsyncSession, user: User):
    if user.role == UserRole.SUPERVISOR and await session.get(SupervisorProfile, user.id) is None:
        session.add(SupervisorProfile(user_id=user.id, max_teams=0))


async def commit_account(session: AsyncSession, user: User) -> User:
    try:
        await session.flush()
        await ensure_supervisor_profile(session, user)
        await session.commit()
    except IntegrityError as exception:
        await session.rollback()
        if getattr(exception.orig, "sqlstate", None) == "23505":
            raise HTTPException(status_code=409, detail="Email is already registered")
        raise
    return user


async def bootstrap_department_admin(session: AsyncSession, data: RegisterRequest) -> User:
    password_hash = await run_in_threadpool(hash_password, data.password)
    await lock_role_management(session)
    if await session.scalar(select(User.id).where(User.role == UserRole.DEPARTMENT_ADMIN).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="A department administrator already exists")
    if await session.scalar(select(User.id).where(func.lower(User.email) == str(data.email))) is not None:
        raise HTTPException(status_code=409, detail="Email is already registered")
    user = User(email=str(data.email), full_name=data.full_name, hashed_password=password_hash, role=UserRole.DEPARTMENT_ADMIN)
    session.add(user)
    return await commit_account(session, user)


async def create_staff_user(session: AsyncSession, actor_id: int, data: StaffUserCreate) -> User:
    password_hash = await run_in_threadpool(hash_password, data.password)
    await lock_role_management(session)
    await verify_administrator(session, actor_id)
    user = User(email=str(data.email), full_name=data.full_name, hashed_password=password_hash, role=data.role)
    session.add(user)
    return await commit_account(session, user)


@workflow_transaction
async def change_user_role(session: AsyncSession, actor_id: int, user_id: int, role: UserRole) -> User:
    await lock_role_management(session)
    await verify_administrator(session, actor_id)
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role == role:
        await ensure_supervisor_profile(session, user)
        return user
    if user.role == UserRole.DEPARTMENT_ADMIN and user.deactivated_at is None:
        admin_count = await session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == UserRole.DEPARTMENT_ADMIN, User.deactivated_at.is_(None))
        )
        if admin_count <= 1:
            raise HTTPException(status_code=409, detail="The last active department administrator cannot be demoted")
    if user.id == actor_id:
        raise HTTPException(status_code=409, detail="Administrators cannot change their own role")
    if role != UserRole.STUDENT and await session.scalar(select(StudentProfile.id).where(StudentProfile.user_id == user.id)) is not None:
        raise HTTPException(status_code=409, detail="An existing student profile must be resolved before changing role")
    if user.role == UserRole.SUPERVISOR and role != UserRole.SUPERVISOR:
        if await session.scalar(select(Topic.id).where(Topic.supervisor_id == user.id).limit(1)) is not None:
            raise HTTPException(status_code=409, detail="A supervisor who owns topics cannot change role")
        profile = await session.get(SupervisorProfile, user.id)
        if profile is not None:
            await session.execute(delete(SupervisorInterest).where(SupervisorInterest.supervisor_id == user.id))
            await session.delete(profile)
    previous_role = user.role
    user.role = role
    clear_setup_tokens(user)
    await ensure_supervisor_profile(session, user)
    record_admin_action(
        session, actor_id, AdminAuditAction.ROLE_CHANGED, target_user_id=user.id,
        details={"previous_role": previous_role.value, "new_role": role.value},
    )
    return user


def clear_setup_tokens(user):
    user.activation_token_hash = None
    user.activation_expires_at = None
    user.password_reset_token_hash = None
    user.password_reset_expires_at = None


@workflow_transaction
async def deactivate_account(session, actor_id, user_id):
    await lock_role_management(session)
    await verify_administrator(session, actor_id)
    if user_id == actor_id:
        raise HTTPException(status_code=409, detail="Administrators cannot deactivate themselves")

    user = await session.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.deactivated_at is None:
        user.deactivated_at = datetime.now(timezone.utc)
        user.auth_version += 1
        clear_setup_tokens(user)
        record_admin_action(
            session, actor_id, AdminAuditAction.ACCOUNT_DEACTIVATED, target_user_id=user.id,
        )
        await session.flush()
    return AccountDeactivationOut(user_id=user.id, deactivated_at=user.deactivated_at)
