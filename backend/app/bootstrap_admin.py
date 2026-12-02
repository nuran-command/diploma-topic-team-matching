import argparse
import asyncio
from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError

from app.core.database import engine, session_factory
from app.schemas.auth import RegisterRequest
from app.services.roles import bootstrap_department_admin


async def run_bootstrap(data: RegisterRequest):
    try:
        async with session_factory() as session:
            user = await bootstrap_department_admin(session, data)
            print(f"Department administrator created: {user.email}")
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    password = getpass("Administrator password: ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match")
    try:
        data = RegisterRequest(email=args.email, full_name=args.name, password=password)
    except ValidationError:
        parser.error("Invalid administrator details or password")
    try:
        asyncio.run(run_bootstrap(data))
    except HTTPException as exception:
        parser.error(exception.detail)


if __name__ == "__main__":
    main()
