"""Formatting helpers shared by schema loaders and registries."""

from __future__ import annotations

from pydantic import ValidationError

__all__ = ["format_validation_error"]


def format_validation_error(error: ValidationError) -> str:
    """Flatten a Pydantic validation error into one safe message."""
    parts: list[str] = []
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"]) or "<root>"
        parts.append(f"{location}: {item['msg']}")
    return "; ".join(parts)
