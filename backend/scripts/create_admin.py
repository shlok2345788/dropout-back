"""Create an administrator account interactively (the password is never echoed or logged).

Usage:  python -m scripts.create_admin --email admin@example.edu --name "Jane Admin"
"""
from __future__ import annotations

import argparse
import asyncio
import getpass

from app.core.security import Role
from app.database.migrations import run_migrations
from app.database.mongo import connect, disconnect
from app.schemas.auth import UserCreate
from app.services.users import create_user


async def _create(email: str, name: str, password: str) -> None:
    db = await connect()
    try:
        await run_migrations(db)
        await create_user(db, UserCreate(email=email, full_name=name, role=Role.ADMIN, password=password))
    finally:
        await disconnect()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", required=True)
    args = ap.parse_args()
    pw = getpass.getpass("Password (min 10 chars, mixed character types): ")
    if pw != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    asyncio.run(_create(args.email, args.name, pw))
    print(f"Administrator {args.email} created.")


if __name__ == "__main__":
    main()
