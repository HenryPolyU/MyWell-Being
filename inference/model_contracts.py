from __future__ import annotations

from typing import Any, Callable, Protocol, Sequence


class TextGenerationService(Protocol):
    def generate(
        self,
        system_prompt: str,
        user_input: str,
        history: Sequence[tuple[str, str]] | None = None,
        max_new_tokens: int | None = None,
        do_sample: bool = True,
        temperature: float = 0.7,
    ) -> str:
        ...


class MultimodalService(Protocol):
    def analyze(
        self,
        video_path: str | None,
        audio_path: str,
        prompt_path: str,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        ...


TextRunner = Callable[..., str]
