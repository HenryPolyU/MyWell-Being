"""Persistence helpers for completed assessments and survey routing."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from uuid import UUID

from sqlalchemy.orm import Session

from app.database import get_engine
from app.media_storage import StoredMedia, delete_stored_media, store_original_media
from app.models import MediaArtifact, Report, WellbeingSession


MediaSource = tuple[str, Path, str, str]


def persist_wellbeing_result(
    *,
    session_id: UUID,
    user_id: UUID,
    session_type: str,
    input_data: dict[str, Any],
    result_data: dict[str, Any],
    report_content: dict[str, Any] | None = None,
    media_sources: Sequence[MediaSource] = (),
) -> None:
    stored_media: list[StoredMedia] = []
    try:
        for media_role, source_path, content_type, suffix in media_sources:
            stored_media.append(
                store_original_media(source_path, session_id, media_role, content_type, suffix)
            )

        with Session(get_engine()) as database:
            database.add(WellbeingSession(
                id=session_id,
                user_id=user_id,
                session_type=session_type,
                created_at=datetime.now(timezone.utc),
                completed_at=datetime.now(timezone.utc),
                input_data=input_data,
                result_data=result_data,
            ))
            database.flush()
            for media in stored_media:
                database.add(MediaArtifact(
                    session_id=session_id,
                    user_id=user_id,
                    media_role=media.media_role,
                    content_type=media.content_type,
                    storage_key=media.storage_key,
                    size_bytes=media.size_bytes,
                    sha256=media.sha256,
                ))
            if report_content is not None:
                database.add(Report(
                    session_id=session_id,
                    user_id=user_id,
                    content=report_content,
                ))
            database.commit()
    except Exception:
        for media in stored_media:
            delete_stored_media(media.storage_key)
        raise