from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings

PENDING_ACTIVATION_PASSWORD = "!pending-activation"


def signing_key() -> str:
    if settings.SECRET_KEY is None:
        raise RuntimeError("Configure SECRET_KEY before starting the API")
    return settings.SECRET_KEY.get_secret_value()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("ascii"))
    except (ValueError, UnicodeError):
        return False


def create_access_token(user_id: int, auth_version: int = 0) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iat": now,
            "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "token_type": "access",
            "ver": auth_version,
        },
        signing_key(),
        algorithm="HS256",
    )


def decode_access_token(token: str) -> tuple[int, int]:
    claims = jwt.decode(
        token,
        signing_key(),
        algorithms=["HS256"],
        issuer=settings.JWT_ISSUER,
        audience=settings.JWT_AUDIENCE,
        options={"require": ["sub", "iat", "exp", "iss", "aud", "token_type"]},
    )
    subject = claims["sub"]
    version = claims.get("ver", 0)
    if (
        not isinstance(subject, str)
        or not subject.isascii()
        or not subject.isdecimal()
        or len(subject) > 10
        or not 1 <= int(subject) <= 2147483647
        or claims["token_type"] != "access"
        or type(claims["iat"]) is not int
        or type(claims["exp"]) is not int
        or claims["exp"] <= claims["iat"]
        or type(version) is not int
        or not 0 <= version <= 2147483647
    ):
        raise jwt.InvalidTokenError("Invalid access token claims")
    return int(subject), version
