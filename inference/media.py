"""Media decoding and in-memory preprocessing utilities."""
from __future__ import annotations

import math
import os
from typing import List, Optional, Tuple

import cv2
import librosa
from PIL import Image


def _select_frame_indices(frame_count: int, max_frames: int) -> List[int]:
    if frame_count <= max_frames or max_frames <= 1:
        return [0] if frame_count > 0 else []

    step = (frame_count - 1) / (max_frames - 1)
    indices = [int(round(i * step)) for i in range(max_frames)]
    return [min(frame_count - 1, max(0, idx)) for idx in indices]


def load_frames(
    video_path: str,
    max_frames: int = 60,
    max_duration: Optional[float] = None,
) -> Tuple[List[Image.Image], float, int, float]:
    """Load uniformly sampled frames from a video file."""
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video not found: {video_path}")

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise IOError(f"Unable to open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    effective_frame_count = frame_count

    if max_duration is not None:
        max_frames_from_duration = int(math.ceil(max_duration * fps))
        effective_frame_count = min(frame_count, max_frames_from_duration)

    if effective_frame_count <= 0:
        cap.release()
        return [], fps, frame_count, 0.0

    frames = []
    for frame_index in _select_frame_indices(effective_frame_count, max_frames):
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        ret, frame = cap.read()
        if ret:
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frames.append(Image.fromarray(frame_rgb))

    cap.release()
    return frames, fps, frame_count, effective_frame_count / fps


def load_audio(
    audio_path: str,
    sr: int = 16000,
    max_duration: Optional[float] = None,
) -> Tuple[object, int, float]:
    """Load audio as mono samples at the requested sample rate."""
    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"Audio not found: {audio_path}")

    audio, _sr = librosa.load(audio_path, sr=sr, mono=True)
    duration = len(audio) / sr
    return audio, sr, duration


def resize_frames(
    frames: List[Image.Image],
    max_width: int = 800,
    max_height: int = 800,
) -> List[Image.Image]:
    """Resize frames while preserving aspect ratio and avoiding upscaling."""
    resized = []
    for image in frames:
        copy = image.copy()
        copy.thumbnail((max_width, max_height), Image.LANCZOS)
        resized.append(copy)
    return resized


def ensure_frame_count(frames: List[Image.Image], target_count: int) -> List[Image.Image]:
    """Duplicate the final frame until the requested count is reached."""
    if target_count <= 0:
        return []
    if not frames:
        raise ValueError("No frames available to ensure frame count")

    result = list(frames)
    while len(result) < target_count:
        result.append(result[-1].copy())
    return result[:target_count]
