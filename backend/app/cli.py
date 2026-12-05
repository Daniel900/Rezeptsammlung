"""Command line helpers.

python -m app.cli create-admin --email admin@example.com --name "Admin"
python -m app.cli reset-link --email user@example.com
"""

import argparse
import getpass
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import AccountToken, User
from app.security.passwords import PasswordPolicyError, check_policy, hash_password
from app.security.tokens import hash_token, new_token


def create_admin(email: str, name: str) -> int:
    email = email.lower()
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.", file=sys.stderr)
        return 1
    try:
        check_policy(password, email=email)
    except PasswordPolicyError as e:
        print(f"Password rejected: {e}", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            user.role = "admin"
            user.password_hash = hash_password(password)
            user.is_active = True
            print(f"Existing user {email} promoted to admin and password updated.")
        else:
            db.add(User(email=email, display_name=name, password_hash=hash_password(password), role="admin"))
            print(f"Admin {email} created.")
        db.commit()
    return 0


def reset_link(email: str) -> int:
    settings = get_settings()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            print("User not found.", file=sys.stderr)
            return 1
        token = new_token()
        db.add(
            AccountToken(
                kind="reset",
                token_hash=hash_token(token),
                user_id=user.id,
                expires_at=datetime.now(UTC) + timedelta(hours=settings.reset_valid_hours),
            )
        )
        db.commit()
    print(f"{settings.public_base_url.rstrip('/')}/reset-password#{token}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-admin")
    p.add_argument("--email", required=True)
    p.add_argument("--name", default="Admin")
    r = sub.add_parser("reset-link")
    r.add_argument("--email", required=True)
    args = parser.parse_args(argv)
    if args.cmd == "create-admin":
        return create_admin(args.email, args.name)
    return reset_link(args.email)


if __name__ == "__main__":
    raise SystemExit(main())
