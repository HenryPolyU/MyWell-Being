from fastapi.testclient import TestClient

import app.main as main_module


def test_health_returns_service_status(monkeypatch):
    monkeypatch.setattr(main_module, "sessions", {})

    response = TestClient(main_module.app).get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "activeConversationSessions": 0,
    }


def test_latest_session_is_empty_before_assessment(monkeypatch):
    monkeypatch.setattr(main_module, "latest_assessment_session", None)

    response = TestClient(main_module.app).get("/sessions/latest")

    assert response.status_code == 200
    assert response.json() == {"source": "backend", "session": None}


def test_assessment_returns_503_while_model_is_loading(monkeypatch):
    monkeypatch.setattr(main_module, "conversation_agent", None)

    response = TestClient(main_module.app).post(
        "/assessment",
        json={"answers": {"situation": "I feel overwhelmed."}},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Text model is still loading"


def test_conversation_message_rejects_unknown_session():
    response = TestClient(main_module.app).post(
        "/conversation/message",
        json={"session_id": "missing", "text": "Hello"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversation session not found"


def test_conversation_finish_rejects_unknown_session():
    response = TestClient(main_module.app).post(
        "/conversation/finish",
        json={"session_id": "missing"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversation session not found"