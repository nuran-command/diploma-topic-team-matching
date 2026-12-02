from app.core.security import create_access_token


def authorization(user):
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}
