from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.main as main_module
from app.auth import get_authenticated_user
from app.models import Base, Report, User, WellbeingSession


def test_development_conversation_and_report_share_user_id(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_user = User(email="tdg@polyu.edu.hk", password_hash="test-only")
    with Session(engine) as database:
        database.add(test_user)
        database.commit()
        database.refresh(test_user)

    class FakeConversationAgent:
        def __init__(self, text_service, prompt_file, resource_retriever=None):
            self.text_service = text_service
            self.prompt_file = prompt_file
            self.resource_retriever = resource_retriever
            self.history = []

    class FakeBaseAgent:
        text_service = object()

    monkeypatch.setattr(main_module, "get_engine", lambda: engine)
    main_module.app.dependency_overrides[get_authenticated_user] = lambda: test_user
    monkeypatch.setattr(main_module, "ConversationAgent", FakeConversationAgent)
    monkeypatch.setattr(main_module, "PerceptionAgent", lambda **_kwargs: object())
    monkeypatch.setattr(main_module, "ReportAgent", lambda: object())
    monkeypatch.setattr(main_module, "conversation_agent", FakeBaseAgent())
    monkeypatch.setattr(main_module, "model_manager", None)
    monkeypatch.setattr(main_module, "sessions", {})
    main_module.app.dependency_overrides[get_authenticated_user] = lambda: test_user

    def run_workflow(_session, message):
        if message["type"] == "start":
            return {"reply": "Welcome."}
        if message["type"] == "converse":
            return {"reply": "Thanks for sharing."}
        return {
            "report": {"overall_summary": "A test report."},
            "scores": {"engagement": 0.8},
            "perception_result": {"evidence": []},
        }

    monkeypatch.setattr(main_module, "_run", run_workflow)

    client = TestClient(main_module.app)
    start_response = client.post("/conversation/start", json={"mode": "Shallow"})
    session_id = start_response.json()["session_id"]
    message_response = client.post(
        "/conversation/message",
        json={"session_id": session_id, "text": "I had a difficult day."},
    )
    finish_response = client.post("/conversation/finish", json={"session_id": session_id})

    assert start_response.status_code == 200
    assert message_response.status_code == 200
    assert finish_response.status_code == 200

    with Session(engine) as database:
        conversation = database.scalar(select(WellbeingSession))
        report = database.scalar(select(Report))

        assert conversation is not None
        assert conversation.user_id == test_user.id
        assert conversation.completed_at is not None
        assert conversation.conversation == [
            {"user": "I had a difficult day.", "reply": "Thanks for sharing."}
        ]
        assert report is not None
        assert report.user_id == conversation.user_id
        assert report.session_id == conversation.id
        assert report.content["report"]["overall_summary"] == "A test report."

    latest_report = client.get("/conversation/latest-report")
    assert latest_report.status_code == 200
    assert latest_report.json()["session_id"] == str(conversation.id)
    assert latest_report.json()["report"]["overall_summary"] == "A test report."


def test_conversation_session_is_not_accessible_to_another_user(monkeypatch, isolated_authenticated_database):
    engine, authenticated_user = isolated_authenticated_database
    other_user = User(email="other@example.com", password_hash="test-only")
    with Session(engine) as database:
        database.add(other_user)
        database.commit()
        database.refresh(other_user)

    monkeypatch.setattr(main_module, "sessions", {
        "another-users-session": {"user_id": other_user.id, "mode": "Shallow"}
    })

    response = TestClient(main_module.app).post(
        "/conversation/message",
        json={"session_id": "another-users-session", "text": "Try to read it"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversation session not found"
