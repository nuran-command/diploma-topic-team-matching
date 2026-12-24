import hmac
from datetime import timedelta
from math import ceil

from fastapi import HTTPException
from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.core.security import signing_key
from app.models.entities import AuthRateLimit
from app.services.workflow import workflow_transaction

WINDOW = timedelta(minutes=1)
PASSWORD_ACCOUNT_LIMIT = 8
CLIENT_LIMITS = {
    "login": 60,
    "reset_password": 30,
    "issue_reset": 20,
    "entra_start": 60,
    "entra_exchange": 60,
    "entra_link": 60,
}


async def charge(session, scope, value, limit, now):
    key = hmac.digest(
        signing_key().encode(), f"auth-rate-limit:{scope}:{value}".encode(), "sha256"
    ).hex()
    expires_at = now + WINDOW
    expired = AuthRateLimit.expires_at <= now
    statement = insert(AuthRateLimit).values(key=key, attempts=1, expires_at=expires_at)
    statement = statement.on_conflict_do_update(
        index_elements=[AuthRateLimit.key],
        set_={
            "attempts": case((expired, 1), else_=AuthRateLimit.attempts + 1),
            "expires_at": case((expired, expires_at), else_=AuthRateLimit.expires_at),
        },
        where=or_(expired, AuthRateLimit.attempts < limit),
    ).returning(AuthRateLimit.key)
    if await session.scalar(statement) is not None:
        return None

    retry_at, checked_at = (
        await session.execute(
            select(AuthRateLimit.expires_at, func.clock_timestamp()).where(
                AuthRateLimit.key == key
            )
        )
    ).one()
    return max(1, ceil((retry_at - checked_at).total_seconds()))


@workflow_transaction
async def reserve(session, action, client, email):
    now = await session.scalar(select(func.clock_timestamp()))
    retry_after = await charge(session, action, client, CLIENT_LIMITS[action], now)
    if retry_after is None and email is not None:
        retry_after = await charge(
            session, "password_account", email, PASSWORD_ACCOUNT_LIMIT, now
        )

    expired = (
        select(AuthRateLimit.key)
        .where(AuthRateLimit.expires_at <= now)
        .order_by(AuthRateLimit.expires_at)
        .limit(32)
        .with_for_update(skip_locked=True)
    )
    await session.execute(delete(AuthRateLimit).where(AuthRateLimit.key.in_(expired)))
    return retry_after


async def enforce_auth_limit(session, request, action, *, email=None, actor_id=None):
    if actor_id is not None:
        client = str(actor_id)
    else:
        client = request.client.host if request.client else "unknown"
    retry_after = await reserve(session, action, client, email)
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many authentication requests",
            headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
        )
