import base64
import hashlib
import time
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.api import entra
from app.core.config import settings
from app.core.security import PENDING_ACTIVATION_PASSWORD, hash_password
from app.models.enums import UserRole

pytestmark = pytest.mark.asyncio
BASE = "/api/v1/auth/entra"


@pytest.fixture
def configured(monkeypatch):
    tenant, client_id = str(uuid4()), str(uuid4())
    monkeypatch.setattr(settings, "ENTRA_TENANT_ID", tenant)
    monkeypatch.setattr(settings, "ENTRA_CLIENT_ID", client_id)
    monkeypatch.setattr(settings, "ENTRA_CLIENT_SECRET", settings.SECRET_KEY)
    monkeypatch.setattr(settings, "ENTRA_REDIRECT_URI", "http://localhost:5173/")
    return tenant, client_id


async def test_missing_configuration(monkeypatch):
    monkeypatch.setattr(settings, "ENTRA_TENANT_ID", "")
    with pytest.raises(entra.HTTPException) as error:
        await entra.start(entra.Response())
    assert error.value.status_code == 503


async def test_pkce_signature_and_claims(configured, monkeypatch):
    tenant, client_id = configured
    start = await entra.start(entra.Response())
    params = parse_qs(urlsplit(start["url"]).query)
    tx = entra.read_ticket(start["transaction"], "authorize")
    assert params["state"] == [tx["state"]]
    assert params["code_challenge_method"] == ["S256"]
    assert params["code_challenge"] == [
        base64.urlsafe_b64encode(hashlib.sha256(tx["verifier"].encode()).digest()).decode().rstrip("=")
    ]
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    key.update(kid="test", use="sig")
    now = int(time.time())
    claims = dict(sub="subject", tid=tenant, oid=str(uuid4()), nonce=tx["nonce"],
                  iss=f"{entra.HOST}/{tenant}/v2.0", aud=client_id, iat=now, exp=now + 60)

    def handler(request):
        if request.method == "POST":
            assert parse_qs(request.content.decode())["code_verifier"] == [tx["verifier"]]
            token = jwt.encode(claims, private, algorithm="RS256", headers={"kid": "test"})
            return httpx.Response(200, json={"id_token": token})
        return httpx.Response(200, json={"keys": [key]})

    original = httpx.AsyncClient
    monkeypatch.setattr(entra.httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler)))
    assert (await entra.microsoft_identity("test-code", tx))[0] == tenant + ":" + claims["oid"]
    for field, value in (("nonce", "wrong"), ("tid", str(uuid4())), ("aud", "bad"),
                         ("iss", "bad"), ("exp", now - 120), ("oid", "bad")):
        before, claims[field] = claims[field], value
        with pytest.raises(entra.HTTPException):
            await entra.microsoft_identity("test-code", tx)
        claims[field] = before
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(entra.HTTPException):
        await entra.microsoft_identity("test-code", tx)


async def test_link_requires_password_and_keeps_local_role(client, actors, configured, monkeypatch, session):
    user = actors[UserRole.STUDENT]
    user.hashed_password = hash_password("local-password")
    await session.commit()
    identity = configured[0] + ":" + str(uuid4())

    async def provider(code, transaction):
        return identity, actors[UserRole.DEPARTMENT_ADMIN].email

    monkeypatch.setattr(entra, "microsoft_identity", provider)

    async def exchange():
        start = (await client.post(BASE + "/start")).json()
        payload = {"state": "wrong", "transaction": start["transaction"], "code": "code"}
        assert (await client.post(BASE + "/exchange", json=payload)).status_code == 400
        payload["state"] = parse_qs(urlsplit(start["url"]).query)["state"][0]
        return await client.post(BASE + "/exchange", json=payload)

    first = (await exchange()).json()
    assert "access_token" not in first
    data = {"proof": first["proof"], "email": user.email, "password": "incorrect"}
    assert (await client.post(BASE + "/link", json=data)).status_code == 401
    data["password"] = "local-password"
    assert (await client.post(BASE + "/link", json=data)).status_code == 200
    assert (await client.post(BASE + "/link", json=data)).status_code == 409
    token = (await exchange()).json()["access_token"]
    me = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token})
    assert me.json()["role"] == "STUDENT"
    assert me.json()["id"] == user.id
    user.hashed_password = PENDING_ACTIVATION_PASSWORD
    await session.commit()
    assert (await exchange()).status_code == 403
