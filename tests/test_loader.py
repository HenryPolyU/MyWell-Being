import pytest
from inference.loader import load_frames, load_audio


def test_load_frames_missing_file():
    with pytest.raises(FileNotFoundError):
        load_frames("nonexistent.mp4")


def test_load_audio_missing_file():
    with pytest.raises(FileNotFoundError):
        load_audio("nonexistent.mp3")
