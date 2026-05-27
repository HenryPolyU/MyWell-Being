"""Pydantic schema definitions for experiment feedback."""
from typing import Any, Dict
from pydantic import BaseModel


class ExperimentTiming(BaseModel):
    start_time: str
    end_time: str
    elapsed_seconds: float


class ExperimentResult(BaseModel):
    config: Dict[str, Any]
    timing: ExperimentTiming
    model_response: Any
