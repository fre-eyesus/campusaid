"""Operational commands.

    uv run python -m app.cli create-admin --email admin@example.edu --name "Ada Admin"

The password is read from the CAMPUSAID_ADMIN_PASSWORD environment variable, or prompted
for interactively, so it never appears in shell history or process listings.
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.core.security import hash_password, password_policy_errors
from app.db.session import get_sessionmaker
from app.modules.audit.service import AuditAction, record
from app.modules.users.models import User, UserRole


def create_admin(email: str, name: str) -> int:
    email = email.strip().lower()
    password = os.environ.get("CAMPUSAID_ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    errors = password_policy_errors(password, email=email)
    if errors:
        print("Password rejected: " + " ".join(errors), file=sys.stderr)
        return 1
    with get_sessionmaker()() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            print(f"A user with email {email} already exists.", file=sys.stderr)
            return 1
        user = User(
            full_name=name.strip(),
            email=email,
            password_hash=hash_password(password),
            role=UserRole.ADMIN,
        )
        db.add(user)
        db.flush()
        record(
            db,
            AuditAction.USER_CREATED,
            actor_id=None,
            entity_type="user",
            entity_id=user.id,
            details={"role": "admin", "via": "cli"},
        )
        db.commit()
        print(f"Created administrator {email}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin", help="Create an administrator account.")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    if args.command == "create-admin":
        return create_admin(args.email, args.name)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
