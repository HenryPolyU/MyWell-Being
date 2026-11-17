"""Administrator CLI for creating trial accounts and resetting credentials."""

import argparse
import secrets
from datetime import datetime, timedelta, timezone
import re

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import PASSWORD_HASHER
from app.database import get_engine
from app.models import AuthSession, User


def normalize_email(email: str) -> str:
    normalized = email.strip().casefold()
    if len(normalized) > 320 or not re.fullmatch(
        r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
        r"@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+",
        normalized,
    ):
        raise ValueError("Provide a valid ASCII email address.")
    return normalized


def temporary_credentials() -> tuple[str, str, datetime]:
    # A letter prefix keeps credentials unchanged in formula-safe spreadsheet exports.
    password = "T-" + secrets.token_urlsafe(18)
    return password, PASSWORD_HASHER.hash(password), datetime.now(timezone.utc) + timedelta(hours=48)


def issue_temporary_password(
    email: str, *, reset: bool = False, admin: bool = False
) -> tuple[str, datetime]:
    if admin and reset:
        raise ValueError("Use create --admin for a new administrator; reset never changes roles.")
    email = normalize_email(email)
    password, password_hash, expires_at = temporary_credentials()
    with Session(get_engine()) as database:
        user = database.scalar(select(User).where(func.lower(User.email) == email).with_for_update())
        if reset:
            if user is None:
                raise ValueError("Account does not exist. Use create for a new participant.")
            if not user.is_active:
                raise ValueError("Account is disabled; password reset does not reactivate it.")
            database.execute(
                update(User).where(User.id == user.id).values(
                    password_hash=password_hash,
                    must_change_password=True,
                    temporary_password_expires_at=expires_at,
                )
            )
            database.execute(
                update(AuthSession)
                .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
                .values(revoked_at=datetime.now(timezone.utc))
            )
        else:
            if user is not None:
                raise ValueError("Account already exists. Use reset explicitly to replace its credentials.")
            database.add(User(
                email=email, password_hash=password_hash,
                is_admin=admin,
                must_change_password=True, temporary_password_expires_at=expires_at,
            ))
        database.commit()
    return password, expires_at


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage trial accounts without a mail server.")
    parser.add_argument("action", choices=("create", "reset"))
    parser.add_argument("email")
    parser.add_argument("--admin", action="store_true", help="Create a new administrator (create only).")
    arguments = parser.parse_args()
    try:
        password, expires_at = issue_temporary_password(
            arguments.email, reset=arguments.action == "reset", admin=arguments.admin
        )
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    except SQLAlchemyError as error:
        parser.exit(
            1, f"Account operation failed ({type(error).__name__}). Check database and migrations; "
            "no password will be displayed. Retry or explicitly reset after checking account status.\n",
        )
    print(f"Account: {normalize_email(arguments.email)}")
    print(f"Temporary password: {password}")
    print(f"Expires at: {expires_at.isoformat()} (UTC)")
    print("Share privately with the verified participant. First sign-in requires a password change.")
    print("Do not save this output in logs, shared files, chat groups, or source control.")


if __name__ == "__main__":
    main()
