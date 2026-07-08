import json
import pytest
from inference.assessment_agent import InferenceEngine


def test_engine_missing_files(tmp_path):
    engine = InferenceEngine()
    # provide paths that don't exist to ensure clear error behavior
    with pytest.raises(FileNotFoundError):
        engine.run(str(tmp_path / "no_video.mp4"), str(tmp_path / "no_audio.mp3"), "prompts.txt")


def test_score_model_response_with_valid_report():
    engine = InferenceEngine()
    model_response = {
        "evidence": [
            {"evidence_id": "E1", "confidence": "high"},
            {"evidence_id": "E2", "confidence": "medium"},
        ],
        "pattern_mapping": [
            {
                "dimension": "engagement",
                "level": "high",
                "supporting_evidence_ids": ["E1", "E2"],
                "rationale": "Strong eye contact and active gestures",
            }
        ],
    }

    scores = engine._score_model_response(model_response)
    assert isinstance(scores, dict)
    assert "engagement" in scores
    assert scores["engagement"] is not None


def test_score_model_response_with_json_string():
    engine = InferenceEngine()
    model_response = json.dumps(
        {
            "evidence": [
                {"evidence_id": "E1", "confidence": "high"},
            ],
            "pattern_mapping": [
                {
                    "dimension": "confidence",
                    "level": "medium",
                    "supporting_evidence_ids": ["E1"],
                    "rationale": "Speaker appears calm but occasionally hesitant.",
                }
            ],
        }
    )

    scores = engine._score_model_response(model_response)
    assert isinstance(scores, dict)
    assert "confidence" in scores
    assert scores["confidence"] is not None


def test_score_model_response_preserves_indicator_names():
    engine = InferenceEngine()
    model_response = {
        "evidence": [
            {"evidence_id": "E1", "confidence": "high"},
            {"evidence_id": "E2", "confidence": "medium"},
        ],
        "pattern_mapping": [
            {
                "indicator": "mood",
                "level": "low",
                "supporting_evidence_ids": ["E1"],
                "rationale": "Distressed state",
            },
            {
                "indicator": "energy",
                "level": "low",
                "supporting_evidence_ids": ["E2"],
                "rationale": "Fatigued",
            },
            {
                "indicator": "sleep",
                "level": "unknown",
                "supporting_evidence_ids": [],
                "rationale": "No direct evidence",
            },
        ],
    }

    scores = engine._score_model_response(model_response)
    assert isinstance(scores, dict)
    assert "mood" in scores
    assert "energy" in scores
    assert "sleep" in scores
    assert scores["mood"] is not None
    assert scores["energy"] is not None
    assert scores["sleep"] is None
