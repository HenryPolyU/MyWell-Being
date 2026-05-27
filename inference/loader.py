"""Media loading utilities: video frames and audio."""
from typing import List, Tuple
from PIL import Image
import cv2
import os
import librosa


def load_frames(video_path: str, interval_seconds: int = 1, max_frames: int = 60) -> Tuple[List[Image.Image], float, int]:
    """Load frames from a video file at roughly every `interval_seconds` seconds.

    Returns:
        frames: list of PIL.Image
        fps: frames-per-second of source
        frame_count: total frames in source
    """
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video not found: {video_path}")

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise IOError(f"Unable to open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    frames = []
    interval = max(int(fps * max(1, interval_seconds)), 1)

    for i in range(0, frame_count, interval):
        if len(frames) >= max_frames:
            break
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ret, frame = cap.read()
        if not ret:
            continue
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        pil_image = Image.fromarray(frame_rgb)
        frames.append(pil_image)

    cap.release()
    return frames, fps, frame_count


def load_audio(audio_path: str, sr: int = 16000, max_duration: int = 60):
    """Load audio and trim to max_duration (seconds).

    Returns numpy array and sample rate.
    """
    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"Audio not found: {audio_path}")

    audio, _sr = librosa.load(audio_path, sr=sr, mono=True)
    duration = len(audio) / sr
    if duration > max_duration:
        audio = audio[: int(max_duration * sr)]
    return audio, sr
