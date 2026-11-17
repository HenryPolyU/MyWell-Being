"""Administrator-only participant provisioning. Plaintext credentials are never persisted."""

import csv
import io
import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import BoundedSemaphore
from typing import Any, Generator, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import get_admin_user, temporary_password_is_expired
from app.database import get_engine
from app.manage_user import normalize_email, temporary_credentials
from app.models import AdminAccountOperation, AuthSession, User


router = APIRouter(prefix="/admin/users", tags=["administrator"])
logger = logging.getLogger("mywellbeing")
MAX_CSV_BYTES = 128 * 1024
MAX_CSV_ROWS = 500
provisioning_slot = BoundedSemaphore(1)


class ImportRow(BaseModel):
    row: int
    email: str
    status: Literal["ready", "invalid", "duplicate", "existing", "created"]
    message: str
    temporary_password: str | None = None
    expires_at: datetime | None = None


class ImportResult(BaseModel):
    rows: list[ImportRow]
    operation_id: str | None = None


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"


@contextmanager
def _provisioning() -> Generator[None, None, None]:
    if not provisioning_slot.acquire(blocking=False):
        raise HTTPException(
            status_code=429, detail="Another account operation is running. Please retry later.",
            headers={"Retry-After": "30"},
        )
    try:
        yield
    finally:
        provisioning_slot.release()


def _check_actor(database: Session, actor: User) -> None:
    current = database.scalar(select(User).where(User.id == actor.id).with_for_update())
    if (
        current is None or not current.is_active or not current.is_admin
        or current.must_change_password or temporary_password_is_expired(current)
    ):
        raise HTTPException(status_code=403, detail="Administrator access required")


def _parse_csv(file: UploadFile) -> list[ImportRow]:
    content = file.file.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV must be no larger than 128 KiB.")
    try:
        reader = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
        if next(reader, None) != ["email"]:
            raise HTTPException(status_code=422, detail="Use a UTF-8 CSV with exactly one header: email.")
        rows: list[ImportRow] = []
        seen: set[str] = set()
        for number, fields in enumerate(reader, start=2):
            if len(rows) >= MAX_CSV_ROWS:
                raise HTTPException(status_code=422, detail="CSV supports at most 500 participant rows.")
            if len(fields) != 1:
                rows.append(ImportRow(
                    row=number, email="", status="invalid", message="Expected exactly one email column.",
                ))
                continue
            try:
                email = normalize_email(fields[0])
            except ValueError:
                rows.append(ImportRow(
                    row=number, email=fields[0][:320], status="invalid", message="Invalid email address.",
                ))
                continue
            duplicate = email in seen
            seen.add(email)
            rows.append(ImportRow(
                row=number, email=email, status="duplicate" if duplicate else "ready",
                message="Repeated in this file." if duplicate else "Ready to create.",
            ))
        if not rows:
            raise HTTPException(status_code=422, detail="CSV contains no participant rows.")
        return rows
    except (UnicodeDecodeError, csv.Error) as error:
        raise HTTPException(status_code=422, detail="Invalid CSV. Save as UTF-8 CSV and try again.") from error


def _mark_existing(database: Session, rows: list[ImportRow]) -> None:
    emails = [row.email for row in rows if row.status == "ready"]
    if not emails:
        return
    existing = set(database.scalars(select(func.lower(User.email)).where(func.lower(User.email).in_(emails))))
    for row in rows:
        if row.status == "ready" and row.email in existing:
            row.status, row.message = "existing", "Account already exists; left unchanged."


@router.post("/preview", response_model=ImportResult)
def preview_users(
    response: Response, file: UploadFile = File(...), actor: User = Depends(get_admin_user),
) -> ImportResult:
    _no_store(response)
    rows = _parse_csv(file)
    try:
        with Session(get_engine()) as database:
            _check_actor(database, actor)
            _mark_existing(database, rows)
    except SQLAlchemyError as error:
        logger.error("admin CSV preview failed (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="Unable to preview accounts. Please retry.") from error
    return ImportResult(rows=rows)


@router.post("/import", response_model=ImportResult)
def import_users(
    response: Response, file: UploadFile = File(...), actor: User = Depends(get_admin_user),
) -> ImportResult:
    _no_store(response)
    rows = _parse_csv(file)
    with _provisioning():
        try:
            with Session(get_engine()) as database:
                _check_actor(database, actor)
                _mark_existing(database, rows)
                dialect = database.get_bind().dialect.name
                if dialect not in {"postgresql", "sqlite"}:
                    raise RuntimeError("Account import requires PostgreSQL or SQLite.")
                insert = postgresql_insert if dialect == "postgresql" else sqlite_insert
                for row in rows:
                    if row.status != "ready":
                        continue
                    password, password_hash, expiry = temporary_credentials()
                    created_id = database.scalar(
                        insert(User).values(
                            email=row.email, password_hash=password_hash,
                            must_change_password=True, temporary_password_expires_at=expiry,
                            is_admin=False,
                        ).on_conflict_do_nothing(index_elements=["email"]).returning(User.id)
                    )
                    if created_id is None:
                        row.status, row.message = "existing", "Account already exists; left unchanged."
                    else:
                        row.status, row.message = "created", "Created; temporary password expires in 48 hours."
                        row.temporary_password, row.expires_at = password, expiry
                operation = AdminAccountOperation(
                    actor_id=actor.id, action="import",
                    created_count=sum(row.status == "created" for row in rows),
                    skipped_count=sum(row.status in {"existing", "duplicate"} for row in rows),
                    invalid_count=sum(row.status == "invalid" for row in rows),
                )
                database.add(operation)
                database.flush()
                operation_id = str(operation.id)
                database.commit()
        except SQLAlchemyError as error:
            logger.error("admin account import failed (%s)", type(error).__name__)
            raise HTTPException(
                status_code=503,
                detail="Import could not be confirmed. Preview again before retrying; existing accounts are never reset.",
            ) from error
    return ImportResult(rows=rows, operation_id=operation_id)


@router.post("/reset", response_model=ImportResult)
def reset_participant(
    request: ResetRequest, response: Response, actor: User = Depends(get_admin_user),
) -> ImportResult:
    _no_store(response)
    try:
        email = normalize_email(request.email)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    with _provisioning():
        try:
            with Session(get_engine()) as database:
                _check_actor(database, actor)
                participant = database.scalar(
                    select(User).where(func.lower(User.email) == email).with_for_update()
                )
                if participant is None:
                    raise HTTPException(status_code=404, detail="Participant account not found.")
                if participant.is_admin or not participant.is_active:
                    raise HTTPException(status_code=403, detail="Only active non-administrator accounts can be reset here.")
                password, password_hash, expiry = temporary_credentials()
                participant.password_hash = password_hash
                participant.must_change_password = True
                participant.temporary_password_expires_at = expiry
                database.execute(
                    update(AuthSession).where(
                        AuthSession.user_id == participant.id, AuthSession.revoked_at.is_(None)
                    ).values(revoked_at=datetime.now(timezone.utc))
                )
                operation = AdminAccountOperation(
                    actor_id=actor.id, action="reset", created_count=0, skipped_count=0, invalid_count=0,
                )
                database.add(operation)
                database.flush()
                operation_id = str(operation.id)
                database.commit()
        except SQLAlchemyError as error:
            logger.error("admin participant reset failed (%s)", type(error).__name__)
            raise HTTPException(
                status_code=503, detail="Reset could not be confirmed. Check account status before retrying.",
            ) from error
    return ImportResult(operation_id=operation_id, rows=[ImportRow(
        row=1, email=email, status="created", message="Password reset; previous sessions revoked.",
        temporary_password=password, expires_at=expiry,
    )])


@router.get("/operations")
def recent_operations(response: Response, actor: User = Depends(get_admin_user)) -> list[dict[str, Any]]:
    _no_store(response)
    try:
        with Session(get_engine()) as database:
            _check_actor(database, actor)
            return [{
                "id": str(row.id), "actor_id": str(row.actor_id), "action": row.action,
                "created_count": row.created_count, "skipped_count": row.skipped_count,
                "invalid_count": row.invalid_count, "created_at": row.created_at,
            } for row in database.scalars(
                select(AdminAccountOperation)
                .order_by(AdminAccountOperation.created_at.desc(), AdminAccountOperation.id.desc()).limit(20)
            )]
    except SQLAlchemyError as error:
        logger.error("admin operation history failed (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="Unable to load account operation history.") from error
