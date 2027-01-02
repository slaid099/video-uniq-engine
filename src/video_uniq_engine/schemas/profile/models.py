"""Engine-owned profile data model and profile family admission schema."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import Field, field_validator

from video_uniq_engine.schemas.common.models import StrictModel
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.qc.models import Geometry

__all__ = ["Profile", "ProfileFamily", "ResolutionClass"]


@dataclass(frozen=True)
class ResolutionClass:
    """One allowed output frame class: identifier, width and height."""

    id: str
    width: int
    height: int


@dataclass(frozen=True)
class Profile:
    """Engine-owned recipe: id, deterministic version and ordered effects.

    ``resolution_class`` and ``resolution_class_version`` pin the versioned
    profile-id mapping; ``target_geometry`` is the class frame every render of
    this profile must produce. A profile built as a bare recipe without a
    class keeps empty values and the legacy source geometry.
    """

    id: str
    recipe_version: str
    effects: tuple[ProfileEffect, ...]
    resolution_class: str = ""
    resolution_class_version: str = ""
    target_geometry: Geometry | None = None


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
