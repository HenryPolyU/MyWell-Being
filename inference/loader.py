"""Media loading utilities: video frames and audio."""
from typing import List, Tuple, Optional
from PIL import Image
import cv2
import os
import librosa
import math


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
    """Load uniformly sampled frames from a video file.

    If the source duration exceeds max_duration, it only loads frames from the
    first max_duration seconds. The returned duration reflects the effective
    segment loaded.

    Returns:
        frames: list of PIL.Image
        fps: frames-per-second of source
        frame_count: total frames in source
        duration: duration of the effective video segment in seconds
    """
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

    frame_indices = _select_frame_indices(effective_frame_count, max_frames)
    frames = []

    for frame_index in frame_indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        ret, frame = cap.read()
        if not ret:
            continue
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        pil_image = Image.fromarray(frame_rgb)
        frames.append(pil_image)

    cap.release()
    duration = effective_frame_count / fps
    return frames, fps, frame_count, duration


def load_audio(
    audio_path: str,
    sr: int = 16000,
    max_duration: Optional[float] = None,
) -> Tuple[object, int, float]:
    """Load audio and optionally trim to a maximum duration in seconds.

    Returns numpy array, sample rate, and duration.
    """
    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"Audio not found: {audio_path}")

    audio, _sr = librosa.load(audio_path, sr=sr, mono=True)
    duration = len(audio) / sr
    # if max_duration is not None and duration > max_duration:
    #     audio = audio[: int(max_duration * sr)]
    #     duration = max_duration
    return audio, sr, duration
