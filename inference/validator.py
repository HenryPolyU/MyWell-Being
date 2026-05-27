"""Validation utilities for experiment result JSONs using pydantic."""
from typing import Any, Dict
from pydantic import BaseModel


class ResponseModel(BaseModel):
    config: Dict[str, Any]
    timing: Dict[str, Any]
    model_response: Any


def validate_response(data: Dict[str, Any]) -> ResponseModel:
    """Validate a dictionary against the ResponseModel pydantic schema.

    Raises pydantic.ValidationError if invalid.
    """
    return ResponseModel.parse_obj(data)
