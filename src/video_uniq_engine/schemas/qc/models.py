"""Effect-declared QC expectations: timing, geometry and audio presence."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from video_uniq_engine.schemas.common.models import StrictModel

__all__ = ["Geometry", "QcProfile"]


class Geometry(StrictModel):
    """Expected frame size of a rendered output."""

    width: int = Field(gt=0)
    height: int = Field(gt=0)


class QcProfile(StrictModel):
    """QC expectations declared by one effect plan.

    ``temporal_mapping`` tells QC whether sampled output timestamps map back
    through the segment plan or linearly to the source timeline.
    ``expected_geometry`` overrides the source size when an effect changes it.
    ``audio`` states whether the source audio stream must survive the effect.
    """

    temporal_mapping: Literal["segment_map", "identity"] = "identity"
    expected_geometry: Geometry | None = None
    audio: Literal["preserve", "drop"] = "preserve"
