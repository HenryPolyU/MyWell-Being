from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

import app.persistence as persistence
from app.models import Base, MediaArtifact, Report, User, WellbeingSession


def test_persist_wellbeing_result_stores_payload_report_and_private_media(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///:memory:")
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