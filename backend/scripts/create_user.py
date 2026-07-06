"""Create (or update the password of) a control-plane user.

Usage:
    python -m scripts.create_user EMAIL [PASSWORD] [--name NAME] [--role ROLE]

If PASSWORD is omitted, you are prompted (keeps the secret out of shell history
and the process list). Roles: admin | operator | viewer (default: admin).
"""
from __future__ import annotations

import argparse
import asyncio
import getpass

from sqlalchemy import select

from app.security import hash_password
from db.models import User
from db.session import session_scope


async def _run(email: str, password: str, name: str | None, role: str) -> None:
    email = email.strip().lower()
    async with session_scope() as session:
        existing = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()
        if existing is not None:
            existing.password_hash = hash_password(password)
            existing.role = role
            if name:
                existing.name = name
            action = "updated"
        else:
            session.add(
                User(
                    email=email,
                    name=name,
                    role=role,
                    password_hash=hash_password(password),
                )
            )
            action = "created"
    print(f"User {action}: {email} (role={role})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or update a STARK user.")
    parser.add_argument("email")
    parser.add_argument("password", nargs="?", default=None)
    parser.add_argument("--name", default=None)
    parser.add_argument("--role", default="admin", choices=["admin", "operator", "viewer"])
    args = parser.parse_args()

    password = args.password or getpass.getpass("Password: ")
    if not password:
        parser.error("password must not be empty")
    asyncio.run(_run(args.email, password, args.name, args.role))


if __name__ == "__main__":
    main()
