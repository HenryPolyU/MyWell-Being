import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from inference.survey_agent import SurveyAgent


@pytest.fixture(autouse=True)
def isolate_api_test_data(monkeypatch, tmp_path):
    monkeypatch.setenv("MEDIA_STORAGE_DIR", str(tmp_path / "media"))


def test_health_returns_service_status(monkeypatch):
    monkeypatch.setattr(main_module, "sessions", {})

    response = TestClient(main_module.app).get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "activeConversationSessions": 0,
    }


def test_survey_routing_passes_test_inputs_to_survey_agent(monkeypatch):
    project_root = Path(__file__).resolve().parents[1]
    payload = json.loads(
        (project_root / "tests" / "test_inputs_survey_cbt_act_blend.json").read_text(encoding="utf-8")
    )
    expected_routing = {
        "action": "CONTINUE",
        "therapy_blend": [
            {"framework": "D_IPT_SFBT", "weight": 0.7},
            {"framework": "A_CBT", "weight": 0.3},
        ],
    }

    class FakeSurveyAgent:
        saved_result = None
        log_directory = None

        def route_from_payload(self, received_payload):
            assert received_payload["test_inputs"] == payload["test_inputs"]
            return {"routing": expected_routing}

        def save_routing_log(self, result, results_dir):
            self.saved_result = result
            self.log_directory = results_dir

    fake_agent = FakeSurveyAgent()
    monkeypatch.setattr(main_module, "survey_agent", fake_agent)

    response = TestClient(main_module.app).post("/survey/routing", json=payload)

    assert response.status_code == 200
    assert response.json() == {"source": "backend", "routing": expected_routing}
    assert fake_agent.saved_result is None
    assert fake_agent.log_directory is None


def test_survey_routing_returns_503_while_agent_is_loading(monkeypatch):
    monkeypatch.setattr(main_module, "survey_agent", None)

    response = TestClient(main_module.app).post(
        "/survey/routing",
        json={"test_inputs": []},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Survey agent is still loading"


def test_survey_routing_runs_agent_with_fixture_payload(monkeypatch):
    project_root = Path(__file__).resolve().parents[1]
    payload = json.loads(
        (project_root / "tests" / "test_inputs_survey_cbt_act_blend.json").read_text(encoding="utf-8")
    )

    class FakeTextService:
        def generate(self, **_kwargs):
            return json.dumps({
                "action": "CONTINUE",
                "therapy_blend": [
                    {"framework": "D_IPT_SFBT", "weight": 0.7},
                    {"framework": "A_CBT", "weight": 0.3},
                ],
            })

    agent = SurveyAgent(text_service=FakeTextService())
    monkeypatch.setattr(agent, "save_routing_log", lambda *_args, **_kwargs: "survey_routing.log")
    monkeypatch.setattr(main_module, "survey_agent", agent)

    response = TestClient(main_module.app).post("/survey/routing", json=payload)

    assert response.status_code == 200
    routing = response.json()["routing"]
    assert routing["action"] == "CONTINUE"
    assert len(routing["therapy_blend"]) == 2
    assert sum(item["weight"] for item in routing["therapy_blend"]) == 1.0


def test_survey_student_choice_populates_routing_component():
    project_root = Path(__file__).resolve().parents[1]
    payload = json.loads(
        (project_root / "tests" / "test_inputs_survey_cbt_act_blend.json").read_text(encoding="utf-8")
    )
    payload["test_inputs"].append({"id": "P5", "input": "E_ACT_PPI"})

    class FakeTextService:
        def generate(self, **_kwargs):
            return json.dumps({
                "action": "CONTINUE",
                "therapy_blend": [{"framework": "A_CBT", "weight": 1.0}],
            })

    result = SurveyAgent(text_service=FakeTextService()).route_from_payload(payload)
    student_choice_scores = result["routing"]["routing_components"]["student_choice"]

    assert student_choice_scores["E_ACT_PPI"] == 1.0
    assert student_choice_scores["A_CBT"] == 0.0


def test_survey_rationale_does_not_leak_internal_routing_terms():
    class LeakingTextService:
        def generate(self, **_kwargs):
            return json.dumps({
                "action": "CONTINUE",
                "therapy_blend": [
                    {"framework": "E_ACT_PPI", "weight": 0.6},
                    {"framework": "A_CBT", "weight": 0.4},
                ],
                "rationale": "E_ACT_PPI leads A_CBT (E=8.0, A=7.0); joint-match rule enforced.",
            })

    project_root = Path(__file__).resolve().parents[1]
    payload = json.loads(
        (project_root / "tests" / "test_inputs_survey_cbt_act_blend.json").read_text(encoding="utf-8")
    )
    result = SurveyAgent(text_service=LeakingTextService()).route_from_payload(payload)
    rationale = result["routing"]["rationale"]

    assert "E_ACT_PPI" not in rationale
    assert "A_CBT" not in rationale
    assert "E=8.0" not in rationale
    assert "joint-match" not in rationale
    assert "you've shared" in rationale


def test_survey_routing_log_contains_submitted_inputs_and_result(tmp_path):
    routing = {
        "action": "CONTINUE",
        "therapy_blend": [
            {"framework": "D_IPT_SFBT", "weight": 0.7},
            {"framework": "A_CBT", "weight": 0.3},
        ],
    }
    submitted_inputs = [{"id": 1, "input": "4"}, {"id": "C1", "input": "Test response"}]
    result = {
        "input_payload": {"test_inputs": submitted_inputs},
        "profile": {"pattern_scores": {"A": 7}},
        "routing": routing,
    }

    log_path = SurveyAgent(text_service=object()).save_routing_log(result, str(tmp_path))

    log_content = Path(log_path).read_text(encoding="utf-8")
    assert '"id": 1' in log_content
    assert '"input": "Test response"' in log_content
    assert '"framework": "D_IPT_SFBT"' in log_content
    assert '"weight": 0.3' in log_content


def test_latest_session_is_empty_before_assessment(monkeypatch):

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


def test_conversation_start_selects_prompt_for_companion_mode(monkeypatch):
    class FakeConversationAgent:
        created = []

        def __init__(self, text_service, prompt_file, resource_retriever=None):
            self.text_service = text_service
            self.prompt_file = prompt_file
            self.resource_retriever = resource_retriever
            self.history = []
            self.created.append(self)

        def get_start_message(self):
            return "Hello."

    class FakeBaseConversationAgent:
        text_service = object()

    monkeypatch.setattr(main_module, "ConversationAgent", FakeConversationAgent)
    monkeypatch.setattr(main_module, "conversation_agent", FakeBaseConversationAgent())
    monkeypatch.setattr(main_module, "model_manager", None)
    monkeypatch.setattr(main_module, "sessions", {})
    monkeypatch.setattr(main_module, "_run", lambda _session, _message: {"reply": "Hello."})

    client = TestClient(main_module.app)
    shallow_response = client.post("/conversation/start", json={"mode": "Shallow"})
    deep_response = client.post("/conversation/start", json={"mode": "Deep"})

    assert shallow_response.status_code == 200
    assert deep_response.status_code == 200
    assert shallow_response.json()["reply"] == "Hello."
    assert deep_response.json()["reply"] == "Hello."
    assert Path(FakeConversationAgent.created[0].prompt_file).name == "shallow_prompts.txt"
    assert Path(FakeConversationAgent.created[1].prompt_file).name == "deep_prompts_cbt.txt"
    assert all(
        agent.resource_retriever is main_module.polyu_resource_retriever
        for agent in FakeConversationAgent.created
    )
    assert shallow_response.json()["session_id"] != deep_response.json()["session_id"]


def test_conversation_start_rejects_unknown_mode(monkeypatch):
    monkeypatch.setattr(main_module, "conversation_agent", object())

    response = TestClient(main_module.app).post("/conversation/start", json={"mode": "unknown"})

    assert response.status_code == 422
    assert response.json()["detail"] == "Mode must be 'Shallow' or 'Deep'"


def test_video_assessment_upload_runs_multimodal_workflow(monkeypatch):
    class FakeModelManager:
        def multimodal_service(self):
            return "multimodal-service"

    def convert_audio(source, destination):
        assert source.read_bytes() == b"audio bytes"
        destination.write_bytes(b"wav bytes")

    def convert_video(source, destination):
        assert source.read_bytes() == b"video bytes"
        assert destination.suffix == ".mp4"
        destination.write_bytes(b"normalized mp4 bytes")

    def run_workflow(video_path, audio_path, prompt_path, multimodal_service):
        assert Path(video_path).suffix == ".mp4"
        assert Path(video_path).read_bytes() == b"normalized mp4 bytes"
        assert Path(audio_path).read_bytes() == b"wav bytes"
        assert Path(prompt_path).is_file()
        assert multimodal_service == "multimodal-service"
        return {
            "perception_result": {"model_response": {"evidence": []}},
            "scores": {},
            "report": {"overall_summary": "A video assessment report."},
        }

    monkeypatch.setattr(main_module, "model_manager", FakeModelManager())
    monkeypatch.setattr(main_module, "_convert_assessment_audio", convert_audio)
    monkeypatch.setattr(main_module, "_convert_assessment_video", convert_video)
    monkeypatch.setattr(main_module, "run_assessment_pipeline", run_workflow)

    response = TestClient(main_module.app).post(
        "/assessment/video",
        files={
            "video": ("recording.webm", b"video bytes", "video/webm"),
            "audio": ("recording.webm", b"audio bytes", "audio/webm"),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "backend"
    assert body["session"]["sessionType"] == "multimodal_assessment"
    assert body["session"]["observableCues"]["modality"] == "video"
    assert body["report"]["overall_summary"] == "A video assessment report."


def test_voice_assessment_upload_runs_audio_only_workflow(monkeypatch):
    class FakeModelManager:
        def multimodal_service(self):
            return "multimodal-service"

    def convert_audio(source, destination, max_duration_seconds=300):
        assert source.read_bytes() == b"audio bytes"
        assert max_duration_seconds == 300
        destination.write_bytes(b"wav bytes")

    def run_workflow(video_path, audio_path, prompt_path, multimodal_service):
        assert video_path is None
        assert Path(audio_path).read_bytes() == b"wav bytes"
        assert Path(prompt_path).name == "perception_prompts.txt"
        assert multimodal_service == "multimodal-service"
        return {
            "perception_result": {"model_response": {"evidence": []}},
            "scores": {},
            "report": {"overall_summary": "A voice assessment report."},
        }

    monkeypatch.setattr(main_module, "model_manager", FakeModelManager())
    monkeypatch.setattr(main_module, "_convert_assessment_audio", convert_audio)
    monkeypatch.setattr(main_module, "run_assessment_pipeline", run_workflow)
    response = TestClient(main_module.app).post(
        "/assessment/voice",
        files={"audio": ("recording.webm", b"audio bytes", "audio/webm")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "backend"
    assert body["session"]["sessionType"] == "voice_assessment"
    assert body["session"]["observableCues"]["modality"] == "voice"
    assert body["report"]["overall_summary"] == "A voice assessment report."


def test_conversation_message_rejects_unknown_session():
    response = TestClient(main_module.app).post(
        "/conversation/message",
        json={"session_id": "missing", "text": "Hello"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversation session not found"


def test_conversation_message_returns_deep_workflow_step(monkeypatch, isolated_authenticated_database):
    _engine, user = isolated_authenticated_database
    session = {
        "mode": "Deep",
        "workflow_step": {"phase": 2, "question_number": 1},
        "user_id": user.id,
    }
    monkeypatch.setattr(main_module, "sessions", {"deep-session": session})
    captured_message = {}

    def run_workflow(_session, message):
        captured_message.update(message)
        return {
            "reply": "What emotion came up?",
            "raw_response": '{"phase": 2, "question_number": 2}',
            "workflow_step": {"phase": 2, "question_number": 3},
        }

    monkeypatch.setattr(main_module, "_run", run_workflow)
    monkeypatch.setattr(main_module, "_persist_conversation_turn", lambda *_args: None)

    response = TestClient(main_module.app).post(
        "/conversation/message",
        json={"session_id": "deep-session", "text": "I felt anxious."},
    )

    assert response.status_code == 200
    assert captured_message["mode"] == "Deep"
    assert response.json()["workflow_step"] == {"phase": 2, "question_number": 2}
    assert session["workflow_step"] == {"phase": 2, "question_number": 2}


def test_conversation_finish_rejects_unknown_session():
    response = TestClient(main_module.app).post(
        "/conversation/finish",
        json={"session_id": "missing"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversation session not found"


def test_emotion_save_upserts_existing_daily_entry():
    client = TestClient(main_module.app)
    first_response = client.post(
        "/emotions",
        json={"date": "2026-10-15", "emotion": "Anxious", "intensity": 4},
    )
    second_response = client.post(
        "/emotions",
        json={"date": "2026-10-15", "emotion": "Calm", "intensity": 7},
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert second_response.json()["id"] == first_response.json()["id"]
    assert second_response.json()["emotion"] == "Calm"
    assert second_response.json()["intensity"] == 7
    assert len(client.get("/emotions").json()) == 1