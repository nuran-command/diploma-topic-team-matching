"""Single-tenant Entra sign-in for department-provisioned accounts."""

import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode, urlsplit
from uuid import UUID

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.api.auth import dummy_password_hash
from app.api.dependencies import Session
from app.core.config import settings
from app.core.security import (
    PENDING_ACTIVATION_PASSWORD, create_access_token, signing_key, verify_password,
)
from app.models import User
from app.schemas.auth import Credentials, TokenOut
from app.services.auth_rate_limits import enforce_auth_limit

router = APIRouter(prefix="/auth/entra", tags=["Authentication"])
HOST = "https://login.microsoftonline.com"


class Exchange(BaseModel):
    code: str = Field(min_length=1, max_length=16384, repr=False)
    state: str = Field(min_length=1, max_length=256)
    transaction: str = Field(max_length=4096, repr=False)


class LinkRequest(Credentials):
    proof: str = Field(max_length=4096, repr=False)


class LinkRequired(BaseModel):
    proof: str
    account: str


def configuration():
    try:
        tenant = str(UUID(settings.ENTRA_TENANT_ID))
        client = str(UUID(settings.ENTRA_CLIENT_ID))
        redirect = urlsplit(settings.ENTRA_REDIRECT_URI)
        if not (redirect.scheme == "https" or (
            redirect.scheme == "http" and redirect.hostname == "localhost"
        )):
            raise ValueError
        if not redirect.hostname or redirect.path != "/" or redirect.query or redirect.fragment or redirect.username:
            raise ValueError
        if not settings.ENTRA_CLIENT_SECRET.get_secret_value():
            raise ValueError
    except ValueError:
        raise HTTPException(503, "Microsoft sign-in has not been configured.") from None
    return tenant, client


def issue(purpose, **fields):
    tenant, client = configuration()
    now = int(time.time())
    return jwt.encode({
        "aud": client, "iss": settings.JWT_ISSUER, "purpose": purpose, "tenant": tenant,
        "iat": now, "exp": now + 300, **fields,
    }, signing_key(), algorithm="HS256")


def read_ticket(ticket, purpose):
    tenant, client = configuration()
    try:
        data = jwt.decode(ticket, signing_key(), algorithms=["HS256"], audience=client,
                          issuer=settings.JWT_ISSUER, options={"require": ["exp", "iat"]})
        if data.get("purpose") != purpose or data.get("tenant") != tenant:
            raise jwt.InvalidTokenError
        return data
    except jwt.InvalidTokenError:
        raise HTTPException(400, "Sign-in expired. Start again with Microsoft.") from None


async def limit_entra_start(request: Request, session: Session):
    await enforce_auth_limit(session, request, "entra_start")


@router.post("/start", dependencies=[Depends(limit_entra_start)])
async def start(response: Response):
    response.headers["Cache-Control"] = "no-store"
    tenant, client = configuration()
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    params = urlencode({
        "client_id": client, "redirect_uri": settings.ENTRA_REDIRECT_URI,
        "scope": "openid profile", "response_type": "code", "response_mode": "fragment",
        "state": state, "nonce": nonce, "code_challenge": challenge,
        "code_challenge_method": "S256", "prompt": "select_account",
    })
    # Only the initiating browser tab receives the signed transaction. Never include it in a URL.
    return {
        "url": f"{HOST}/{tenant}/oauth2/v2.0/authorize?{params}",
        "transaction": issue("authorize", verifier=verifier, nonce=nonce, state=state),
    }


async def microsoft_identity(code, transaction):
    tenant, client = configuration()
    issuer = f"{HOST}/{tenant}/v2.0"
    try:
        async with httpx.AsyncClient(timeout=10) as http:
            token = await http.post(f"{HOST}/{tenant}/oauth2/v2.0/token", data={
                "grant_type": "authorization_code", "client_id": client,
                "client_secret": settings.ENTRA_CLIENT_SECRET.get_secret_value(),
                "redirect_uri": settings.ENTRA_REDIRECT_URI,
                "code_verifier": transaction["verifier"], "code": code,
            })
            token.raise_for_status()
            raw = token.json()["id_token"]
            header = jwt.get_unverified_header(raw)
            if header.get("alg") != "RS256" or not header.get("kid"):
                raise ValueError
            keys = await http.get(f"{HOST}/{tenant}/discovery/v2.0/keys")
            keys.raise_for_status()
            key = next((k for k in keys.json()["keys"] if k.get("kid") == header["kid"]
                        and k.get("use") == "sig" and k.get("kty") == "RSA"
                        and k.get("issuer", issuer).replace("{tenantid}", tenant) == issuer), None)
            if not key:
                raise ValueError
            claims = jwt.decode(
                raw, jwt.PyJWK.from_dict(key, algorithm="RS256").key,
                algorithms=["RS256"], audience=client, issuer=issuer,
                options={"strict_aud": True, "require": ["exp", "iat", "sub", "tid", "oid", "nonce"]},
            )
            if (claims["tid"] != tenant or claims["nonce"] != transaction["nonce"]
                    or claims.get("azp", client) != client or not claims["sub"]):
                raise ValueError
            return tenant + ":" + str(UUID(str(claims["oid"]))), str(claims.get("preferred_username") or "Microsoft account")
    except (httpx.HTTPError, jwt.PyJWTError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        raise HTTPException(401, "Microsoft sign-in failed. Start again.") from None


@router.post("/exchange", response_model=TokenOut | LinkRequired)
async def exchange(data: Exchange, request: Request, session: Session, response: Response):
    await enforce_auth_limit(session, request, "entra_exchange")
    response.headers["Cache-Control"] = "no-store"
    transaction = read_ticket(data.transaction, "authorize")
    if not secrets.compare_digest(data.state.encode(), transaction["state"].encode()):
        raise HTTPException(400, "Sign-in state does not match. Start again.")
    identity, label = await microsoft_identity(data.code, transaction)
    user = await session.scalar(select(User).where(User.entra_identity == identity))
    if user is None:
        return LinkRequired(proof=issue("link", identity=identity), account=label)
    if user.deactivated_at is not None:
        raise HTTPException(401, "Microsoft sign-in failed. Start again.")
    if user.hashed_password == PENDING_ACTIVATION_PASSWORD:
        raise HTTPException(403, "Activate your department account first.")
    return TokenOut(access_token=create_access_token(user.id, user.auth_version))


@router.post("/link", response_model=TokenOut)
async def link(data: LinkRequest, request: Request, session: Session, response: Response):
    await enforce_auth_limit(session, request, "entra_link", email=str(data.email))
    response.headers["Cache-Control"] = "no-store"
    ticket = read_ticket(data.proof, "link")
    user = await session.scalar(select(User).where(func.lower(User.email) == str(data.email)).with_for_update())
    active = user is not None and user.deactivated_at is None
    password_hash = user.hashed_password if active else dummy_password_hash
    valid = await run_in_threadpool(verify_password, data.password, password_hash)
    if not active or not valid or user.hashed_password == PENDING_ACTIVATION_PASSWORD:
        raise HTTPException(401, "Check your department email and password. Activate your account first.")
    if user.entra_identity is not None:
        raise HTTPException(409, "This department account is already linked.")
    user.entra_identity = ticket["identity"]
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "This Microsoft account is already linked.") from None
    return TokenOut(access_token=create_access_token(user.id, user.auth_version))
