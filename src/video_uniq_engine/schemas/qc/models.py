"""Effect-declared QC expectations: timing, geometry and audio presence."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, model_validator

from video_uniq_engine.schemas.common.models import StrictModel

__all__ = ["Geometry", "OutputColor", "QcProfile", "SolidWindow"]


class Geometry(StrictModel):
    """Expected frame size of a rendered output."""

    width: int = Field(gt=0)
    height: int = Field(gt=0)


class OutputColor(StrictModel):
    """Expected pixel format, range and matrix of a color-wave output."""

    pixel_format: str = "yuv420p"
    color_range: Literal["tv", "pc"] = "tv"
    colorspace: str = "bt709"


class SolidWindow(StrictModel):
    """A deliberate solid-color stretch in the rendered timeline."""

    start: float = Field(ge=0.0)
    end: float = Field(gt=0.0)

    @model_validator(mode="after")
    def _validate_order(self) -> Self:
        if self.end <= self.start:
            raise ValueError("end must be greater than start")
        return self


class QcProfile(StrictModel):
    """QC expectations declared by one effect plan.

    ``temporal_mapping`` tells QC whether sampled output timestamps map back
    through the segment plan or linearly to the source timeline.
    ``expected_geometry`` overrides the source size when an effect changes it.
    ``audio`` states whether the source audio stream must survive the effect.
    ``intentional_solid_windows`` lists output-time stretches, such as
    micro-cut black flashes, that QC must not report as solid-color defects.
    ``output_color`` pins the pixel format, range and matrix of a color-wave
    output. ``color_adjusted`` marks a profile whose active color filters may
    legitimately turn a colored scene gray.
    """

    temporal_mapping: Literal["segment_map", "identity"] = "identity"
    expected_geometry: Geometry | None = None
    audio: Literal["preserve", "drop"] = "preserve"
    intentional_solid_windows: tuple[SolidWindow, ...] = ()
    output_color: OutputColor | None = None
    color_adjusted: bool = False
