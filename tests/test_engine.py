import pytest
from inference.engine import InferenceEngine


def test_engine_missing_files(tmp_path):
    engine = InferenceEngine()
    # provide paths that don't exist to ensure clear error behavior
    with pytest.raises(FileNotFoundError):
        engine.run(str(tmp_path / "no_video.mp4"), str(tmp_path / "no_audio.mp3"), "prompts.txt")
