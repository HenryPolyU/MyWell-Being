"""Interactively set a password for the configured local test account."""

import getpass
import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import PASSWORD_HASHER
from app.database import get_engine
from app.models import User


def set_test_user_password() -> str:
    if os.environ.get("APP_ENV") != "development":
        raise RuntimeError("Test account password changes are allowed only when APP_ENV=development")

    email = os.environ.get("DEV_TEST_USER_EMAIL", "").strip().casefold()
    if not email:
        raise RuntimeError("DEV_TEST_USER_EMAIL must be set")

    password = getpass.getpass("New test account password: ")
    confirmation = getpass.getpass("Confirm password: ")
    if not password:
        raise ValueError("Password must not be empty")
    if password != confirmation:
        raise ValueError("Passwords do not match")

    with Session(get_engine()) as database:
        user = database.scalar(select(User).where(func.lower(User.email) == email))
        if user is None:
            raise LookupError(f"Test account not found: {email}")
        user.password_hash = PASSWORD_HASHER.hash(password)
        database.commit()
    return email


if __name__ == "__main__":
    print(f"Password updated for {set_test_user_password()}")