import json

from fastapi.testclient import TestClient

import app.main as main_module


class FakeQwenAgent:
    def __init__(self):
        self.calls = []

    def _run_model(self, system_prompt, user_input, **kwargs):
        self.calls.append(user_input)
        return json.dumps(
            {
                "behavioral_summary": "The participant described pressure and replaying a difficult moment.",
                "evidence": [
                    {
                        "evidence_id": "E1",
                        "timestamp": "text",
                        "modality": "text",
                        "observed_behavior": "The participant described a stressful deadline.",
                        "possible_interpretation": "This may indicate pressure.",
                        "confidence": "medium",
                    },
                    {
                        "evidence_id": "E2",
                        "timestamp": "text",
                        "modality": "text",
                        "observed_behavior": "The participant replayed the meeting afterward.",
                        "possible_interpretation": "This may indicate ongoing reflection.",
                        "confidence": "medium",
                    },
                ],
                "pattern_mapping": [
                    {
                        "indicator": "balance",
                        "level": "low",
                        "supporting_evidence_ids": ["E1"],
                        "rationale": "The deadline created pressure.",
                    },
                    {
                        "indicator": "focus",
                        "level": "medium",
                        "supporting_evidence_ids": ["E2"],
                        "rationale": "The participant reflected on the event.",
                    },
                ],
                "audit_flags": ["Text-only self-report; no video or audio cues were available."],
            }
        )


def test_text_assessment_generates_backend_report(monkeypatch):
    fake_agent = FakeQwenAgent()
    monkeypatch.setattr(main_module, "conversation_agent", fake_agent)
    payload = {
        "answers": {
            "situation": "A group project deadline felt overwhelming.",
            "feeling": "I felt tired and frustrated.",
            "meaning": "I thought I had to carry the responsibility alone.",
            "response": "I went quiet and replayed the meeting.",
            "selfQuestion": "Why does fairness feel so personal?",
            "freeReflection": "I want to respond more clearly next time.",
        }
    }

    response = TestClient(main_module.app).post("/assessment", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "backend"
    assert body["session"]["sessionType"] == "text_assessment"
    assert body["report"]["status"] == "ok"
    assert body["report"]["suggestedDepth"] == "Deep"
    assert body["report"]["disclaimer"]
    assert fake_agent.calls
    assert "A group project deadline felt overwhelming." in fake_agent.calls[0]


def test_text_assessment_rejects_empty_answers(monkeypatch):
    monkeypatch.setattr(main_module, "conversation_agent", FakeQwenAgent())
    response = TestClient(main_module.app).post(
        "/assessment",
        json={"answers": {"situation": "", "feeling": ""}},
    )

    assert response.status_code == 422
