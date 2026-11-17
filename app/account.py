"""Authenticated account management and private data export."""

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import (
    PASSWORD_HASHER, clear_auth_cookie, get_authenticated_user, get_password_change_user,
    temporary_password_is_expired,
)
from app.database import get_engine
from app.models import (
    AuthSession, EmotionEntry, MediaArtifact, Report, User, UserMemoryItem, WellbeingSession,
)


router = APIRouter(prefix="/account", tags=["account"])
logger = logging.getLogger("mywellbeing")


class PasswordChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr
    new_password: SecretStr


def _account_details(user: User) -> dict[str, Any]:
    return {"id": user.id, "email": user.email, "created_at": user.created_at}


def _revoke_all_sessions(database: Session, user_id: UUID) -> None:
    database.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )


@router.get("")
def account_details(
    response: Response, user: User = Depends(get_authenticated_user)
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return _account_details(user)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    request: PasswordChangeRequest,
    response: Response,
    user: User = Depends(get_password_change_user),
) -> Response:
    current_password = request.current_password.get_secret_value()
    new_password = request.new_password.get_secret_value()
    if not 12 <= len(new_password) <= 128 or not new_password.strip():
        raise HTTPException(status_code=422, detail="New password must contain 12 to 128 characters.")
    if new_password == current_password:
        raise HTTPException(status_code=422, detail="Choose a password different from your current password.")
    if not current_password or len(current_password) > 1024:
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    try:
        with Session(get_engine()) as database:
            account = database.scalar(select(User).where(User.id == user.id).with_for_update())
            if account is None or not account.is_active or temporary_password_is_expired(account):
                raise HTTPException(status_code=401, detail="Authentication required")
            try:
                password_valid = PASSWORD_HASHER.verify(current_password, account.password_hash)
            except (ValueError, TypeError):
                password_valid = False
            if not password_valid:
                raise HTTPException(status_code=400, detail="Current password is incorrect.")
            previous_hash = account.password_hash
            new_hash = PASSWORD_HASHER.hash(new_password)
            changed = database.execute(
                update(User)
                .where(User.id == user.id, User.password_hash == previous_hash)
                .values(
                    password_hash=new_hash, must_change_password=False,
                    temporary_password_expires_at=None,
                )
                .returning(User.id)
            ).scalar_one_or_none()
            if changed is None:
                raise HTTPException(status_code=409, detail="Password changed concurrently. Please sign in again.")
            _revoke_all_sessions(database, user.id)
            database.commit()
    except SQLAlchemyError as error:
        logger.error("account password update failed (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="Unable to change password. Please try again.") from error

    clear_auth_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(
    response: Response, user: User = Depends(get_authenticated_user)
) -> Response:
    try:
        with Session(get_engine()) as database:
            _revoke_all_sessions(database, user.id)
            database.commit()
    except SQLAlchemyError as error:
        logger.exception("account session revocation failed")
        raise HTTPException(status_code=503, detail="Unable to sign out all devices. Please try again.") from error
    clear_auth_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/export")
def export_account(
    response: Response, user: User = Depends(get_authenticated_user)
) -> dict[str, Any]:
    try:
        with Session(get_engine()) as database:
            data = {
                "format_version": 1,
                "exported_at": datetime.now(timezone.utc),
                "account": _account_details(user),
                "sessions": [
                    {
                        "id": row.id, "session_type": row.session_type,
                        "created_at": row.created_at, "completed_at": row.completed_at,
                        "conversation": row.conversation, "input_data": row.input_data,
                        "result_data": row.result_data,
                    }
                    for row in database.scalars(
                        select(WellbeingSession).where(WellbeingSession.user_id == user.id)
                        .order_by(WellbeingSession.created_at, WellbeingSession.id)
                    )
                ],
                "reports": [
                    {
                        "id": row.id, "session_id": row.session_id,
                        "created_at": row.created_at, "content": row.content,
                    }
                    for row in database.scalars(
                        select(Report).where(Report.user_id == user.id).order_by(Report.created_at, Report.id)
                    )
                ],
                "emotions": [
                    {
                        "id": row.id, "date": row.date, "emotion": row.emotion,
                        "intensity": row.intensity, "notes": row.notes, "tags": row.tags,
                        "created_at": row.created_at, "updated_at": row.updated_at,
                    }
                    for row in database.scalars(
                        select(EmotionEntry).where(EmotionEntry.user_id == user.id)
                        .order_by(EmotionEntry.date, EmotionEntry.id)
                    )
                ],
                "memory_items": [
                    {
                        "id": row.id, "content": row.content, "category": row.category,
                        "source_type": row.source_type, "source_session_id": row.source_session_id,
                        "is_enabled": row.is_enabled, "created_at": row.created_at,
                        "updated_at": row.updated_at,
                    }
                    for row in database.scalars(
                        select(UserMemoryItem).where(UserMemoryItem.user_id == user.id)
                        .order_by(UserMemoryItem.created_at, UserMemoryItem.id)
                    )
                ],
                "media_artifacts": [
                    {
                        "id": row.id, "session_id": row.session_id, "media_role": row.media_role,
                        "content_type": row.content_type, "size_bytes": row.size_bytes,
                        "created_at": row.created_at,
                    }
                    for row in database.scalars(
                        select(MediaArtifact).where(MediaArtifact.user_id == user.id)
                        .order_by(MediaArtifact.created_at, MediaArtifact.id)
                    )
                ],
                "notes": [
                    "Original audio/video files are not included; media metadata is included.",
                    "Browser-only drafts and already-withheld messages cannot be recovered from this export.",
                ],
            }
    except SQLAlchemyError as error:
        logger.exception("account data export failed")
        raise HTTPException(status_code=503, detail="Unable to export your data. Please try again.") from error
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Disposition"] = 'attachment; filename="mywellbeing-data.json"'
    return data
