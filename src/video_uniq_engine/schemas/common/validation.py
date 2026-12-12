"""Formatting and annotated field helpers shared by schemas."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, ValidationError

__all__ = ["AbsolutePath", "format_validation_error"]


def _require_absolute(value: Path) -> Path:
    """Reject a path that the working directory could silently change."""
    if not value.is_absolute():
        raise ValueError("path must be absolute")
    return value


AbsolutePath = Annotated[Path, AfterValidator(_require_absolute)]


def format_validation_error(error: ValidationError) -> str:
    """Flatten a Pydantic validation error into one safe message."""
    parts: list[str] = []
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"]) or "<root>"
        parts.append(f"{location}: {item['msg']}")
    return "; ".join(parts)
