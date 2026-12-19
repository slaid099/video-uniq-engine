"""Engine-owned profile data model and profile family admission schema."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import Field, field_validator

from video_uniq_engine.schemas.common.models import StrictModel
from video_uniq_engine.schemas.job.models import ProfileEffect

__all__ = ["Profile", "ProfileFamily"]


@dataclass(frozen=True)
class Profile:
    """Engine-owned recipe: id, deterministic version and ordered effects."""

    id: str
    recipe_version: str
    effects: tuple[ProfileEffect, ...]


class ProfileFamily(StrictModel):
    """A calibrated range family that generates profiles for external ids.

    ``effects`` holds validated effect parameter ranges, ``status`` tracks
    admission through the calibration stand, ``evidence`` names the committed
    calibration report under ``calibration/reports/`` and ``budget`` records
    the non-negative distortion budget of the family. Production generation
    accepts only ``approved`` families whose evidence exists; ``candidate``
    families are reachable only through the internal stand API.
    """

    id: str = Field(min_length=1)
    effects: tuple[ProfileEffect, ...]
    status: Literal["candidate", "approved"]
    evidence: str = ""
    budget: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    description: str = ""

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        """Reject a blank family identifier."""
        if not value.strip():
            raise ValueError("profile family id must not be blank")
        return value
