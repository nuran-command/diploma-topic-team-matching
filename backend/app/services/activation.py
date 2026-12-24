from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import HTTPException
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.core.security import PENDING_ACTIVATION_PASSWORD, hash_password
from app.models import User
from app.models.enums import UserRole
from app.schemas.admin import ActivationTokenOut
from app.services.roles import lock_role_management, verify_administrator
from app.services.workflow import workflow_transaction


def pending_import(user):
    return (
        user is not None
        and user.deactivated_at is None
        and user.hashed_password == PENDING_ACTIVATION_PASSWORD
        and user.role in (UserRole.STUDENT, UserRole.SUPERVISOR)
    )


@workflow_transaction
async def issue_activation(session, actor_id, user_id):
    await lock_role_management(session)
    await verify_administrator(session, actor_id)
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.deactivated_at is not None:
        raise HTTPException(status_code=409, detail="Account is deactivated")
    if not pending_import(user):
        raise HTTPException(status_code=409, detail="Only pending imported student or supervisor accounts can be activated")
    token = token_urlsafe(32)
    user.activation_token_hash = sha256(token.encode("ascii")).hexdigest()
    user.activation_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
    await session.flush()
    return ActivationTokenOut(user_id=user.id, activation_token=token, expires_at=user.activation_expires_at)


@workflow_transaction
async def activate_account(session, data):
    digest = sha256(data.token.encode("ascii")).hexdigest()
    user = await session.scalar(select(User).where(User.activation_token_hash == digest).with_for_update().execution_options(populate_existing=True))
    if not pending_import(user) or user.activation_expires_at is None or user.activation_expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Invalid or expired activation token")
    user.hashed_password = await run_in_threadpool(hash_password, data.password)
    user.activation_token_hash = None
    user.activation_expires_at = None
    await session.flush()
