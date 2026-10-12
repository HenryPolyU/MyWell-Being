from uuid import uuid4

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

import app.persistence as persistence
from app.models import Base, MediaArtifact, Report, User, UserMemoryItem, WellbeingSession


def test_persist_wellbeing_result_stores_payload_report_and_private_media(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    user = User(email="tdg@polyu.edu.hk", password_hash="test-only")
    with Session(engine) as database:
        database.add(user)
        database.commit()
        database.refresh(user)

    monkeypatch.setattr(persistence, "get_engine", lambda: engine)
    monkeypatch.setenv("MEDIA_STORAGE_DIR", str(tmp_path / "private-media"))
    source_path = tmp_path / "uploaded.webm"
    source_path.write_bytes(b"test media bytes")
    session_id = uuid4()

    persistence.persist_wellbeing_result(
        session_id=session_id,
        user_id=user.id,
        session_type="video_assessment",
        input_data={"answers": {"feeling": "test"}},
        result_data={"modality": "video"},
        report_content={"report": {"overall_summary": "test report"}},
        media_sources=[("source_video", source_path, "video/webm", ".webm")],
    )

    with Session(engine) as database:
        saved_session = database.get(WellbeingSession, session_id)
        saved_report = database.scalar(select(Report).where(Report.session_id == session_id))
        saved_media = database.scalar(select(MediaArtifact).where(MediaArtifact.session_id == session_id))

    assert saved_session is not None
    assert saved_session.user_id == user.id
    assert saved_session.input_data == {"answers": {"feeling": "test"}}
    assert saved_session.result_data == {"modality": "video"}
    assert saved_report is not None
    assert saved_report.user_id == user.id
    assert saved_media is not None
    assert saved_media.user_id == user.id
    assert saved_media.size_bytes == len(b"test media bytes")
    assert (tmp_path / "private-media" / saved_media.storage_key).read_bytes() == b"test media bytes"
    assert oct((tmp_path / "private-media" / saved_media.storage_key).stat().st_mode & 0o777) == "0o600"


def test_user_memory_item_is_user_scoped_traceable_and_disabled_by_default():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    user = User(email="memory-test@polyu.edu.hk", password_hash="test-only")
    source_session = WellbeingSession(
        user_id=user.id,
        session_type="survey_routing",
        input_data={"test_inputs": []},
        result_data={"routing": {"action": "CONTINUE"}},
    )
    with Session(engine) as database:
        database.add(user)
        database.flush()
        source_session.user_id = user.id
        database.add(source_session)
        database.flush()
        memory_item = UserMemoryItem(
            user_id=user.id,
            content="Prefers gentle, practical check-ins.",
            category="support_preference",
            source_type="survey_derived",
            source_session_id=source_session.id,
        )
        database.add(memory_item)
        database.commit()
        database.refresh(memory_item)
        saved_user_id = user.id
        saved_session_id = source_session.id
        saved_memory_user_id = memory_item.user_id
        saved_memory_session_id = memory_item.source_session_id
        saved_source_type = memory_item.source_type
        saved_is_enabled = memory_item.is_enabled

    assert saved_memory_user_id == saved_user_id
    assert saved_memory_session_id == saved_session_id
    assert saved_source_type == "survey_derived"
    assert saved_is_enabled is False