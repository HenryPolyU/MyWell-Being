from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.main as main_module
import app.persistence as persistence_module
from app.auth import get_authenticated_user
from app.models import Base, MediaArtifact, Report, User, WellbeingSession


@pytest.fixture
def persistence_database(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    test_user = User(email="tdg@polyu.edu.hk", password_hash="test-only")
    with Session(engine) as database:
        database.add(test_user)
        database.commit()
        database.refresh(test_user)

    monkeypatch.setattr(main_module, "get_engine", lambda: engine)
    monkeypatch.setattr(persistence_module, "get_engine", lambda: engine)
    main_module.app.dependency_overrides[get_authenticated_user] = lambda: test_user
    monkeypatch.setenv("MEDIA_STORAGE_DIR", str(tmp_path / "private-media"))
    return engine, test_user, tmp_path


def test_text_assessment_persists_answers_and_report(persistence_database, monkeypatch):
    engine, test_user, _tmp_path = persistence_database
    workflow_result = {
        "report": {"overall_summary": "A text assessment report."},
        "perception_result": {"evidence": ["test cue"]},
        "scores": {"focus": 0.7},
    }
    monkeypatch.setattr(main_module, "conversation_agent", SimpleNamespace(_run_model=lambda *_args: "model"))
    monkeypatch.setattr(
        main_module,
        "run_text_assessment_pipeline",
        lambda answers, _model: {**workflow_result, "received_answers": answers},
    )

    response = TestClient(main_module.app).post(
        "/assessment",
        json={"answers": {"situation": "Test situation", "feeling": "Test feeling"}},
    )

    assert response.status_code == 200
    session_id = UUID(response.json()["session"]["id"])
    with Session(engine) as database:
        saved_session = database.get(WellbeingSession, session_id)
        saved_report = database.scalar(select(Report).where(Report.session_id == session_id))

    assert saved_session is not None
    assert saved_session.user_id == test_user.id
    assert saved_session.input_data["answers"]["feeling"] == "Test feeling"
    assert saved_report is not None
    assert saved_report.user_id == test_user.id
    assert saved_report.content["report"] == workflow_result["report"]

    latest_response = TestClient(main_module.app).get("/sessions/latest")
    assert latest_response.status_code == 200
    assert latest_response.json()["session"]["id"] == str(session_id)


def test_survey_routing_persists_submitted_inputs_and_routing(persistence_database, monkeypatch):
    engine, test_user, _tmp_path = persistence_database

    class FakeSurveyAgent:
        def route_from_payload(self, payload):
            return {"routing": {"action": "CONTINUE"}, "profile": {"pattern_scores": {"A": 2}}}

        def save_routing_log(self, *_args, **_kwargs):
            return "survey-routing.log"

    monkeypatch.setattr(main_module, "survey_agent", FakeSurveyAgent())
    request_payload = {"version": "test", "test_inputs": [{"id": "P1", "input": "test answer"}]}

    response = TestClient(main_module.app).post("/survey/routing", json=request_payload)

    assert response.status_code == 200
    with Session(engine) as database:
        saved_session = database.scalar(
            select(WellbeingSession).where(WellbeingSession.session_type == "survey_routing")
        )
    assert saved_session is not None
    assert saved_session.user_id == test_user.id
    assert saved_session.input_data["test_inputs"] == request_payload["test_inputs"]
    assert saved_session.result_data["routing"]["action"] == "CONTINUE"
    assert saved_session.result_data["profile"]["pattern_scores"] == {"A": 2}


def _fake_media_pipeline(monkeypatch):
    class FakeModelManager:
        def multimodal_service(self):
            return "test-multimodal-service"

    def convert_audio(source: Path, destination: Path) -> None:
        destination.write_bytes(source.read_bytes())

    def convert_video(source: Path, destination: Path) -> None:
        destination.write_bytes(source.read_bytes())

    def run_pipeline(video_path, audio_path, _prompt_path, multimodal_service):
        assert multimodal_service == "test-multimodal-service"
        if video_path is not None:
            assert Path(video_path).read_bytes() == b"original video"
        assert Path(audio_path).read_bytes() == b"original audio"
        return {
            "report": {"overall_summary": "A media assessment report."},
            "perception_result": {"evidence": []},
            "scores": {},
        }

    monkeypatch.setattr(main_module, "model_manager", FakeModelManager())
    monkeypatch.setattr(main_module, "_convert_assessment_audio", convert_audio)
    monkeypatch.setattr(main_module, "_convert_assessment_video", convert_video)
    monkeypatch.setattr(main_module, "run_assessment_pipeline", run_pipeline)


def test_nim_video_assessment_skips_redundant_backend_transcode(persistence_database, monkeypatch):
    _engine, _test_user, _tmp_path = persistence_database

    class FakeMultimodalService:
        provider = "nvidia_nim"

    multimodal_service = FakeMultimodalService()

    class FakeModelManager:
        def multimodal_service(self):
            return multimodal_service

    def convert_audio(source: Path, destination: Path) -> None:
        destination.write_bytes(source.read_bytes())

    def unexpected_video_transcode(_source: Path, _destination: Path) -> None:
        raise AssertionError("NIM should preprocess video only once")

    def run_pipeline(video_path, audio_path, _prompt_path, multimodal_service):
        assert multimodal_service is not None
        assert multimodal_service.provider == "nvidia_nim"
        assert Path(video_path).read_bytes() == b"original video"
        assert Path(audio_path).read_bytes() == b"original audio"
        return {
            "report": {"overall_summary": "A media assessment report."},
            "perception_result": {"evidence": []},
            "scores": {},
        }

    monkeypatch.setattr(main_module, "model_manager", FakeModelManager())
    monkeypatch.setattr(main_module, "_convert_assessment_audio", convert_audio)
    monkeypatch.setattr(main_module, "_convert_assessment_video", unexpected_video_transcode)
    monkeypatch.setattr(main_module, "run_assessment_pipeline", run_pipeline)

    response = TestClient(main_module.app).post(
        "/assessment/video",
        files={
            "video": ("recording.webm", b"original video", "video/webm"),
            "audio": ("recording-audio.webm", b"original audio", "audio/webm"),
        },
    )

    assert response.status_code == 200


def test_video_assessment_persists_original_media_and_metadata(persistence_database, monkeypatch):
    engine, test_user, tmp_path = persistence_database
    _fake_media_pipeline(monkeypatch)

    response = TestClient(main_module.app).post(
        "/assessment/video",
        files={
            "video": ("recording.webm", b"original video", "video/webm"),
            "audio": ("recording-audio.webm", b"original audio", "audio/webm"),
        },
    )

    assert response.status_code == 200
    session_id = UUID(response.json()["session"]["id"])
    with Session(engine) as database:
        saved_session = database.get(WellbeingSession, session_id)
        artifacts = database.scalars(
            select(MediaArtifact).where(MediaArtifact.session_id == session_id)
        ).all()
        saved_report = database.scalar(select(Report).where(Report.session_id == session_id))

    assert saved_session is not None
    assert saved_session.user_id == test_user.id
    assert {artifact.media_role for artifact in artifacts} == {"source_video", "source_audio"}
    assert saved_report is not None
    for artifact in artifacts:
        stored_file = tmp_path / "private-media" / artifact.storage_key
        expected = b"original video" if artifact.media_role == "source_video" else b"original audio"
        assert stored_file.read_bytes() == expected
        assert artifact.user_id == test_user.id


def test_voice_assessment_persists_original_media_and_metadata(persistence_database, monkeypatch):
    engine, test_user, tmp_path = persistence_database

    class FakeModelManager:
        def multimodal_service(self):
            return "test-multimodal-service"

    monkeypatch.setattr(main_module, "model_manager", FakeModelManager())
    monkeypatch.setattr(
        main_module,
        "_convert_assessment_audio",
        lambda source, destination, max_duration_seconds=300: destination.write_bytes(source.read_bytes()),
    )
    monkeypatch.setattr(
        main_module,
        "run_assessment_pipeline",
        lambda video_path, audio_path, _prompt_path, multimodal_service: {
            "report": {"overall_summary": "A voice report."},
            "perception_result": {"evidence": []},
            "scores": {},
        },
    )

    response = TestClient(main_module.app).post(
        "/assessment/voice",
        files={"audio": ("voice.webm", b"original voice audio", "audio/webm")},
    )

    assert response.status_code == 200
    session_id = UUID(response.json()["session"]["id"])
    with Session(engine) as database:
        saved_session = database.get(WellbeingSession, session_id)
        artifact = database.scalar(select(MediaArtifact).where(MediaArtifact.session_id == session_id))

    assert saved_session is not None
    assert saved_session.user_id == test_user.id
    assert artifact is not None
    assert artifact.media_role == "source_voice"
    assert artifact.user_id == test_user.id
    assert (tmp_path / "private-media" / artifact.storage_key).read_bytes() == b"original voice audio"