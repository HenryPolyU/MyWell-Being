from __future__ import annotations

from datetime import datetime, timezone
from functools import wraps
import json
import logging
import os
from pathlib import Path
from time import perf_counter
from typing import Any, Callable, ParamSpec, TypeVar


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SYSTEM_LOG_PATH = Path(os.environ.get("MYWELLBEING_SYSTEM_LOG", PROJECT_ROOT / "system.log"))
P = ParamSpec("P")
R = TypeVar("R")


def _system_logger() -> logging.Logger:
    logger = logging.getLogger("mywellbeing.system")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        SYSTEM_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(SYSTEM_LOG_PATH, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    return logger


def log_workflow_event(
    workflow: str,
    event: str,
    *,
    node: str | None = None,
    details: dict[str, Any] | None = None,
    level: int = logging.INFO,
) -> None:
    payload: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "component": "langgraph",
        "workflow": workflow,
        "event": event,
    }
    if node is not None:
        payload["node"] = node
    if details:
        payload["details"] = details
    _system_logger().log(level, json.dumps(payload, ensure_ascii=False, sort_keys=True))


def log_workflow_node(workflow: str, node: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorator(function: Callable[P, R]) -> Callable[P, R]:
        @wraps(function)
        def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
            started = perf_counter()
            log_workflow_event(workflow, "node_start", node=node)
            try:
                result = function(*args, **kwargs)
            except Exception as exc:
                log_workflow_event(
                    workflow,
                    "node_error",
                    node=node,
                    details={
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "duration_ms": round((perf_counter() - started) * 1000, 2),
                    },
                    level=logging.ERROR,
                )
                raise
            result_keys = sorted(result.keys()) if isinstance(result, dict) else []
            log_workflow_event(
                workflow,
                "node_end",
                node=node,
                details={
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                    "result_keys": result_keys,
                },
            )
            return result

        return wrapped

    return decorator