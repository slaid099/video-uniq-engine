"""Shared base model for the schema dictionary."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

__all__ = ["StrictModel"]


class StrictModel(BaseModel):
    """Base model that rejects unknown fields and stays immutable."""

    model_config = ConfigDict(extra="forbid", frozen=True)
