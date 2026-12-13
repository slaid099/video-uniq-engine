"""Shared min/max validator for effect parameter models.

Every effect model exposes flat ``*_min``/``*_max`` pairs. This base rejects
non-finite values and inverted ranges so a typo cannot silently produce a
random range.
"""

from __future__ import annotations

import math
from typing import Self

from pydantic import model_validator

from video_uniq_engine.schemas.common.models import StrictModel

__all__ = ["RangeModel"]


class RangeModel(StrictModel):
    """Base model that cross-validates every flat ``min``/``max`` pair."""

    def _ranges(self) -> tuple[tuple[float, float], ...]:
        """Collect every flat ``*_min``/``*_max`` pair in field order."""
        fields = type(self).model_fields
        pairs: list[tuple[float, float]] = []
        for name in fields:
            if not name.endswith("_min"):
                continue
            high_name = f"{name[:-4]}_max"
            if high_name in fields:
                pairs.append((getattr(self, name), getattr(self, high_name)))
        return tuple(pairs)

    @model_validator(mode="after")
    def _validate_ranges(self) -> Self:
        """Reject non-finite values and inverted ranges."""
        for low, high in self._ranges():
            if not (math.isfinite(low) and math.isfinite(high)):
                raise ValueError("range values must be finite")
            if low > high:
                raise ValueError("min must not exceed max")
        return self
