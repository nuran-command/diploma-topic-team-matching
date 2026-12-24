from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import CurrentUser, Session
from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.models.enums import UserRole
from app.schemas.auth import ActivationRequest, Credentials, PasswordResetRequest, RegisterRequest, TokenOut, UserOut
from app.services.activation import activate_account
from app.services.auth_rate_limits import enforce_auth_limit
from app.services.password_reset import reset_password

router = APIRouter(prefix="/auth", tags=["Authentication"])
dummy_password_hash = hash_password("invalid-credentials-placeholder")


@router.post("/register", response_model=UserOut, status_code=201)
async def register(data: RegisterRequest, session: Session):
    if not settings.ALLOW_SELF_REGISTRATION:
        raise HTTPException(status_code=403, detail="Contact your department for an activation code")
    user = User(
        email=str(data.email),
        full_name=data.full_name,
        hashed_password=await run_in_threadpool(hash_password, data.password),
        role=UserRole.STUDENT,
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exception:
        await session.rollback()
        if getattr(exception.orig, "sqlstate", None) == "23505":
            raise HTTPException(status_code=409, detail="Email is already registered")
        raise
    return user


@router.post("/login", response_model=TokenOut)
async def login(data: Credentials, request: Request, session: Session):
    await enforce_auth_limit(session, request, "login", email=str(data.email))
    user = await session.scalar(select(User).where(func.lower(User.email) == str(data.email)))
    active = user is not None and user.deactivated_at is None
    password_hash = user.hashed_password if active else dummy_password_hash
    valid = await run_in_threadpool(verify_password, data.password, password_hash)
    if not active or not valid:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenOut(access_token=create_access_token(user.id, user.auth_version))


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser):
    return user


@router.post("/activate", status_code=204)
async def activate(data: ActivationRequest, session: Session):
    await activate_account(session, data)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/reset-password", status_code=204)
async def complete_password_reset(data: PasswordResetRequest, request: Request, session: Session):
    await enforce_auth_limit(session, request, "reset_password")
    await reset_password(session, data)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
