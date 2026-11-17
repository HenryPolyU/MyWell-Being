"""Cookie-based authentication helpers."""

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import AuthSession, User


AUTH_COOKIE_NAME = "mywellbeing_session"
AUTH_SESSION_DAYS = 14
PASSWORD_HASHER = PasswordHash.recommended()
DEFAULT_ALLOWED_ORIGINS = {"http://localhost:3000", "http://127.0.0.1:3000"}


def temporary_password_is_expired(user: User) -> bool:
    if not user.must_change_password:
        return False
    expires_at = user.temporary_password_expires_at
    if expires_at is None:
        return True
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at <= datetime.now(timezone.utc)


def allowed_origins() -> set[str]:
    configured = os.environ.get("CORS_ORIGINS", "")
    if not configured.strip():
        return DEFAULT_ALLOWED_ORIGINS
    return {origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip()}


def verify_browser_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin.rstrip("/") not in allowed_origins():
        raise HTTPException(status_code=403, detail="Request origin is not allowed")


def authenticate_user(email: str, password: str) -> User | None:
    normalized_email = email.strip().casefold()
    with Session(get_engine()) as database:
        user = database.scalar(select(User).where(func.lower(User.email) == normalized_email))
        if user is None or not user.is_active or temporary_password_is_expired(user):
            return None
        try:
            password_valid = PASSWORD_HASHER.verify(password, user.password_hash)
        except (ValueError, TypeError):
            password_valid = False
        if not password_valid:
            return None
        database.expunge(user)
        return user


def create_auth_session(user_id, response: Response, *, expected_password_hash: str) -> None:
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=AUTH_SESSION_DAYS)

    with Session(get_engine()) as database:
        user = database.scalar(select(User).where(User.id == user_id).with_for_update())
        if (
            user is None or not user.is_active or temporary_password_is_expired(user)
            or user.password_hash != expected_password_hash
        ):
            raise HTTPException(status_code=401, detail="Email or password is incorrect")
        if user.must_change_password:
            temporary_expiry = user.temporary_password_expires_at
            if temporary_expiry is not None:
                if temporary_expiry.tzinfo is None:
                    temporary_expiry = temporary_expiry.replace(tzinfo=timezone.utc)
                expires_at = min(expires_at, temporary_expiry)
        database.add(AuthSession(
            user_id=user_id,
            token_hash=token_hash,
            created_at=now,
            expires_at=expires_at,
        ))
        database.commit()

    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=raw_token,
        max_age=max(0, int((expires_at - now).total_seconds())),
        httponly=True,
        secure=os.environ.get("APP_ENV") != "development",
        samesite="lax",
        path="/",
    )


def get_password_change_user(request: Request) -> User:
    """Allow a valid restricted session to identify itself and change password."""
    verify_browser_origin(request)
    raw_token = request.cookies.get(AUTH_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication required")

    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    with Session(get_engine()) as database:
        auth_session = database.scalar(
            select(AuthSession).where(AuthSession.token_hash == token_hash)
        )
        if auth_session is None or auth_session.revoked_at is not None:
            raise HTTPException(status_code=401, detail="Authentication required")
        expires_at = auth_session.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= now:
            raise HTTPException(status_code=401, detail="Authentication required")
        user = database.get(User, auth_session.user_id)
        if user is None or not user.is_active or temporary_password_is_expired(user):
            raise HTTPException(status_code=401, detail="Authentication required")
        database.expunge(user)
        return user


def get_authenticated_user(user: User = Depends(get_password_change_user)) -> User:
    if user.must_change_password:
        raise HTTPException(
            status_code=403,
            detail="Change your temporary password before using the platform.",
            headers={"Cache-Control": "no-store"},
        )
    return user


def get_admin_user(user: User = Depends(get_authenticated_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user


def revoke_auth_session(request: Request) -> None:
    raw_token = request.cookies.get(AUTH_COOKIE_NAME)
    if not raw_token:
        return

    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    with Session(get_engine()) as database:
        auth_session = database.scalar(
            select(AuthSession).where(AuthSession.token_hash == token_hash)
        )
        if auth_session is not None and auth_session.revoked_at is None:
            auth_session.revoked_at = datetime.now(timezone.utc)
            database.commit()


def clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(
        key=AUTH_COOKIE_NAME,
        httponly=True,
        secure=os.environ.get("APP_ENV") != "development",
        samesite="lax",
        path="/",
    )