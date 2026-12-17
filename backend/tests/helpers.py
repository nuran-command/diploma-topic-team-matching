from app.core.security import create_access_token


def authorization(user):
    version = getattr(user, "auth_version", 0)
    token = create_access_token(user.id, version)
    return {"Authorization": f"Bearer {token}"}
