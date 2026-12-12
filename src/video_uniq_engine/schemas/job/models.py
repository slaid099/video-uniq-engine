"""Job and request schemas: legacy v1 jobs and production v2 requests."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import Field, field_validator, model_validator

from video_uniq_engine.schemas.common.models import StrictModel

__all__ = [
    "EffectSpec",
    "Job",
    "ProfileEffect",
    "Recipe",
    "RenderRequest",
    "SegmentSpeedParams",
]


class SegmentSpeedParams(StrictModel):
    """Parameters of the ``segment_speed`` effect."""

    intensity_min: float = 0.04
    intensity_max: float = 0.08
    factor_min: float = 0.96
    factor_max: float = 1.04
    distribution: Literal["uniform"] = "uniform"

    @model_validator(mode="after")
    def _check_ranges(self) -> Self:
        """Reject non-finite values and ranges outside the documented contract."""
        values = (
            self.intensity_min,
            self.intensity_max,
            self.factor_min,
            self.factor_max,
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError("intensity and factor values must be finite")
        if not 0.0 < self.intensity_min <= self.intensity_max < 1.0:
            raise ValueError("intensity requires 0 < intensity_min <= intensity_max < 1")
        if not 0.5 <= self.factor_min <= self.factor_max <= 2.0:
            raise ValueError("factor requires 0.5 <= factor_min <= factor_max <= 2.0")
        return self


class EffectSpec(StrictModel):
    """One effect entry of a legacy v1 recipe."""

    name: Literal["segment_speed"]
    params: SegmentSpeedParams = Field(default_factory=SegmentSpeedParams)


class Recipe(StrictModel):
    """Recipe restricted to exactly one effect in schema version 1."""

    effects: tuple[EffectSpec, ...] = Field(min_length=1, max_length=1)


class Job(StrictModel):
    """A complete render job loaded from a legacy v1 JSON document."""

    schema_version: Literal[1]
    input: Path
    output: Path
    seed: int = Field(strict=True)
    recipe: Recipe

    @field_validator("input", "output")
    @classmethod
    def _must_be_absolute(cls, value: Path) -> Path:
        """Require absolute job paths so the working directory cannot change them."""
        if not value.is_absolute():
            raise ValueError("path must be absolute")
        return value


class ProfileEffect(StrictModel):
    """One effect entry of an engine-owned profile."""

    name: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)


class RenderRequest(StrictModel):
    """Production render request assembled from explicit CLI arguments.

    The caller supplies only paths, a profile id, a copy index and an attempt
    number. Effects, ranges, seeds and FFmpeg settings stay inside the engine.
    """

    schema_version: Literal[2] = 2
    input: Path
    output: Path
    profile: str = Field(min_length=1)
    copy_index: int = Field(ge=0)
    attempt: int = Field(ge=0)
    result: Path

    @field_validator("input", "output", "result")
    @classmethod
    def _must_be_absolute(cls, value: Path) -> Path:
        """Require absolute paths so the working directory cannot change them."""
        if not value.is_absolute():
            raise ValueError("path must be absolute")
        return value
