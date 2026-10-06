"""Create the configured local development test account."""

import os
import secrets

from pwdlib import PasswordHash
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import User


def seed_development_test_user() -> User:
    if os.environ.get("APP_ENV") != "development":
        raise RuntimeError("Test user seeding is allowed only when APP_ENV=development")

    email = os.environ.get("DEV_TEST_USER_EMAIL", "").strip().casefold()
    if not email:
        raise RuntimeError("DEV_TEST_USER_EMAIL must be set")

    with Session(get_engine()) as database:
        user = database.scalar(select(User).where(func.lower(User.email) == email))
        if user is not None:
            return user

        password_hash = PasswordHash.recommended().hash(secrets.token_urlsafe(48))
        user = User(email=email, password_hash=password_hash)
        database.add(user)
        database.commit()
        database.refresh(user)
        return user


if __name__ == "__main__":
    seeded_user = seed_development_test_user()
    print(f"Development test user ready: {seeded_user.email} ({seeded_user.id})")