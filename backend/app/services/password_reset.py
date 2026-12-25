from datetime import datetime, timedelta, timezone
from hashlib import sha256
from math import ceil
from secrets import token_urlsafe

from fastapi import HTTPException
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.core.security import PENDING_ACTIVATION_PASSWORD, hash_password
from app.models import User
from app.models.enums import AdminAuditAction
from app.schemas.admin import PasswordResetTokenOut
from app.services.admin_audit import record_admin_action
from app.services.roles import clear_setup_tokens, lock_role_management, verify_administrator
from app.services.workflow import workflow_transaction


@workflow_transaction
async def issue_password_reset(session, actor_id, user_id):
    await lock_role_management(session)
    await verify_administrator(session, actor_id)
    user = await session.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.deactivated_at is not None:
        raise HTTPException(status_code=409, detail="Account is deactivated")
    if user.hashed_password == PENDING_ACTIVATION_PASSWORD:
        raise HTTPException(
            status_code=409, detail="Pending imported accounts require activation"
        )
    now = datetime.now(timezone.utc)
    if user.password_reset_issued_at is not None:
        remaining = (
            user.password_reset_issued_at + timedelta(minutes=1) - now
        ).total_seconds()
        if remaining > 0:
            raise HTTPException(
                status_code=429,
                detail="Wait before issuing another reset token",
                headers={"Retry-After": str(ceil(remaining))},
            )
    token = token_urlsafe(32)
    user.password_reset_token_hash = sha256(token.encode("ascii")).hexdigest()
    user.password_reset_issued_at = now
    user.password_reset_expires_at = now + timedelta(minutes=30)
    record_admin_action(
        session, actor_id, AdminAuditAction.PASSWORD_RESET_ISSUED, target_user_id=user.id,
    )
    await session.flush()
    return PasswordResetTokenOut(
        user_id=user.id, reset_token=token, expires_at=user.password_reset_expires_at
    )


@workflow_transaction
async def reset_password(session, data):
    digest = sha256(data.token.encode("ascii")).hexdigest()
    user = await session.scalar(
        select(User)
        .where(User.password_reset_token_hash == digest)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        user is None
        or user.deactivated_at is not None
        or user.hashed_password == PENDING_ACTIVATION_PASSWORD
        or user.password_reset_expires_at is None
        or user.password_reset_expires_at <= datetime.now(timezone.utc)
    ):
        raise HTTPException(
            status_code=400, detail="Invalid or expired password reset token"
        )
    user.hashed_password = await run_in_threadpool(hash_password, data.password)
    user.auth_version += 1
    clear_setup_tokens(user)
    await session.flush()
