"""Preprocessing utilities for frames and audio."""
from typing import List
from PIL import Image


def resize_frames(frames: List[Image.Image], max_width: int = 800, max_height: int = 800) -> List[Image.Image]:
    """Resize frames in-place (returns new list) preserving aspect ratio.

    Uses Pillow's thumbnail to keep aspect ratio and avoid upscaling.
    """
    out = []
    for img in frames:
        copy = img.copy()
        copy.thumbnail((max_width, max_height), Image.LANCZOS)
        out.append(copy)
    return out


def ensure_frame_count(frames: List[Image.Image], target_count: int) -> List[Image.Image]:
    """If frames fewer than target_count, duplicate last frame to reach target.

    If frames empty, raises ValueError.
    """
    if target_count <= 0:
        return []
    if not frames:
        raise ValueError("No frames available to ensure frame count")
    out = list(frames)
    while len(out) < target_count:
        out.append(out[-1].copy())
    return out[:target_count]
