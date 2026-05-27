from inference.validator import validate_response


def test_validate_response_minimal():
    sample = {
        "config": {"max_frames": 10},
        "timing": {"start_time": "2026-01-01T00:00:00+00:00", "end_time": "2026-01-01T00:00:01+00:00", "elapsed_seconds": 1.0},
        "model_response": {"text": "ok"},
    }
    validated = validate_response(sample)
    assert validated.config["max_frames"] == 10
