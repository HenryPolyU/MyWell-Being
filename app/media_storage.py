"""Private local storage for original assessment media uploads."""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID


ALLOWED_MEDIA_ROLES = {"source_video", "source_audio", "source_voice"}
ALLOWED_SUFFIXES = {".webm", ".mp4", ".ogg", ".wav"}


@dataclass(frozen=True)
class StoredMedia:
    media_role: str
    content_type: str
    storage_key: str
    size_bytes: int
    sha256: str


def media_storage_root() -> Path:
    configured_path = os.environ.get("MEDIA_STORAGE_DIR")
    if configured_path:
        return Path(configured_path).expanduser().resolve()
    return Path(__file__).resolve().parents[1] / "results" / "media"


def store_original_media(
    source: Path,
    session_id: UUID,
    media_role: str,
    content_type: str,
    suffix: str,
) -> StoredMedia:
    if media_role not in ALLOWED_MEDIA_ROLES or suffix not in ALLOWED_SUFFIXES:
        raise ValueError("Unsupported media role or file extension")

    storage_key = f"{session_id}/{media_role}{suffix}"
    destination = media_storage_root() / storage_key
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size_bytes = 0

    try:
        file_descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with source.open("rb") as source_file, os.fdopen(file_descriptor, "wb") as destination_file:
            while chunk := source_file.read(1024 * 1024):
                destination_file.write(chunk)
                digest.update(chunk)
                size_bytes += len(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise

    return StoredMedia(
        media_role=media_role,
        content_type=content_type,
        storage_key=storage_key,
        size_bytes=size_bytes,
        sha256=digest.hexdigest(),
    )


def delete_stored_media(storage_key: str) -> None:
    root = media_storage_root()
    destination = (root / storage_key).resolve()
    if destination.is_relative_to(root):
        destination.unlink(missing_ok=True)