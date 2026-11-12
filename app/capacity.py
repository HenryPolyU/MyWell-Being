"""Bound concurrent AI workflows and the number of waiting requests."""

import logging
import math
import os
import time
from contextlib import contextmanager
from functools import lru_cache
from threading import BoundedSemaphore
from typing import Generator, Iterator

from fastapi import HTTPException


logger = logging.getLogger("mywellbeing")


class AICapacity:
    def __init__(self, active: int, queued: int, timeout: float):
        if active < 1 or queued < 0 or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("AI capacity requires active >= 1, queued >= 0, and timeout > 0")
        self._admitted = BoundedSemaphore(active + queued)
        self._active = BoundedSemaphore(active)
        self.timeout = timeout

    @contextmanager
    def acquire(self) -> Generator[None, None, None]:
        queued_at = time.monotonic()
        if not self._admitted.acquire(blocking=False):
            logger.warning("AI request rejected: capacity queue is full")
            raise HTTPException(
                status_code=503,
                detail="AI service is busy. Please try again later.",
                headers={"Retry-After": "10"},
            )
        try:
            if not self._active.acquire(timeout=self.timeout):
                logger.warning("AI request rejected: capacity queue timed out")
                raise HTTPException(
                    status_code=503,
                    detail="AI service is busy. Please try again later.",
                    headers={"Retry-After": "10"},
                )
            started_at = time.monotonic()
            logger.info("AI request admitted after %.3fs", started_at - queued_at)
            try:
                yield
            finally:
                logger.info("AI request finished after %.3fs", time.monotonic() - started_at)
                self._active.release()
        finally:
            self._admitted.release()


@lru_cache(maxsize=1)
def get_ai_capacity() -> AICapacity:
    return AICapacity(
        active=int(os.environ.get("AI_MAX_ACTIVE", "4")),
        queued=int(os.environ.get("AI_MAX_QUEUED", "10")),
        timeout=float(os.environ.get("AI_QUEUE_TIMEOUT_SECONDS", "120")),
    )


def admit_ai_work() -> Iterator[None]:
    with get_ai_capacity().acquire():
        yield
