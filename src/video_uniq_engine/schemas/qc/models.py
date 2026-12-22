"""Effect-declared QC expectations: timing, geometry and audio presence."""

from __future__ import annotations

import math
from typing import Literal, Self

from pydantic import Field, model_validator

from video_uniq_engine.schemas.common.models import StrictModel

__all__ = [
    "FrameTimeline",
    "Geometry",
    "OutputColor",
    "QcExpectations",
    "QcProfile",
    "SolidWindow",
]

# FFmpeg prints pts_time with six decimals, so a frame boundary can land a few
# millionths of a frame below an integer; snap that rounding noise to the frame.
_FRAME_SNAP = 1e-3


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


class FrameTimeline(StrictModel):
    """Maps an output timestamp back to the stage-input frame timeline.

    A repeat maps every full input block through ``frame_map``; a time blend
    drops the first input frame, so its first output frame is source frame one.
    ``output_fps`` differs from ``source_fps`` only when speed scaled timestamps.
    ``input_grid`` records whether the stage input follows a uniform rate or the
    frame-aligned segment timeline described by ``grid_fps``. The optional
    ``grid_time_base`` is the input video time base used to size the PTS
    quantization snap tolerance of that segment grid.
    """

    source_fps: float = Field(gt=0.0)
    output_fps: float = Field(gt=0.0)
    drop_first: bool = False
    block: int = Field(default=0, ge=0)
    frame_map: tuple[int, ...] = ()
    input_grid: Literal["uniform", "segment"] = "uniform"
    grid_fps: float | None = Field(default=None, gt=0.0)
    grid_time_base: float | None = Field(default=None, gt=0.0)

    @model_validator(mode="after")
    def _validate_mapping(self) -> Self:
        """Require a complete, non-negative map for every repeating block."""
        if self.block == 0 and self.frame_map:
            raise ValueError("frame map requires a positive block length")
        if self.block > 0 and len(self.frame_map) != self.block:
            raise ValueError("frame map length must equal the block length")
        if any(index < 0 or index >= self.block for index in self.frame_map):
            raise ValueError("frame map index must stay inside its block")
        if self.input_grid == "segment" and self.grid_fps is None:
            raise ValueError("segment grid requires grid_fps")
        if self.input_grid == "uniform" and self.grid_fps is not None:
            raise ValueError("uniform grid must not declare grid_fps")
        if self.input_grid == "uniform" and self.grid_time_base is not None:
            raise ValueError("uniform grid must not declare grid_time_base")
        return self

    def map_time(self, time: float) -> float:
        """Return the source-timeline timestamp of one output timestamp."""
        value = time * self.output_fps
        nearest = round(value)
        frame = int(nearest) if abs(value - nearest) <= _FRAME_SNAP else math.floor(value)
        frame = max(0, frame)
        if self.block:
            frame = (frame // self.block) * self.block + self.frame_map[frame % self.block]
        if self.drop_first:
            frame += 1
        return frame / self.source_fps


class QcExpectations(StrictModel):
    """Technical picture, timing and audio expectations of an effect stage.

    ``bars`` declares intentional letterbox or pillarbox padding, ``static``
    and ``flicker`` mark expected temporal behaviour, and ``dark_corners``
    marks effects such as ``vignette`` whose dark edges are not empty corners.
    ``size`` and ``duration`` state the planned output contract; ``no_audio``
    and the two audio flags cover an intentionally silent or clipped track.
    """

    size: Geometry | None = None
    duration: float | None = Field(default=None, gt=0.0)
    bars: Literal["none", "letterbox", "pillarbox", "both"] = "none"
    static: bool = False
    no_audio: bool = False
    dark_corners: bool = False
    flicker: bool = False
    black_frames: bool = False
    audio_silence: bool = False
    audio_clipping: bool = False


class QcProfile(StrictModel):
    """Integrity QC expectations declared by one effect plan.

    ``temporal_mapping`` tells QC whether sampled output timestamps map back
    through the segment plan or linearly to the source timeline.
    ``expected_geometry`` overrides the source size when an effect changes it.
    ``audio`` states whether the source audio stream must survive the effect.
    ``intentional_solid_windows`` lists output-time stretches, such as
    micro-cut black flashes, that QC must not report as solid-color defects.
    ``output_color`` pins the pixel format, range and matrix of a color-wave
    output. ``color_adjusted`` marks a profile whose active color filters may
    legitimately turn a colored scene gray. ``frame_timelines`` holds every
    exact output-to-input frame map in profile order, so QC can chain them back
    to the source frame. ``frame_count_tolerance`` widens the frame count check
    by the number of frames a decode-accurate input seek may shift.
    """

    temporal_mapping: Literal["segment_map", "identity"] = "identity"
    expected_geometry: Geometry | None = None
    audio: Literal["preserve", "drop"] = "preserve"
    intentional_solid_windows: tuple[SolidWindow, ...] = ()
    output_color: OutputColor | None = None
    color_adjusted: bool = False
    expected_duration: float | None = Field(default=None, gt=0.0)
    expected_frame_count: int | None = Field(default=None, ge=0)
    expected_fps: float | None = Field(default=None, gt=0.0)
    expected_audio_duration: float | None = Field(default=None, gt=0.0)
    expected_audio_streams: int | None = Field(default=None, ge=0)
    expected_audio_sample_rate: int | None = Field(default=None, gt=0)
    expected_audio_channels: int | None = Field(default=None, gt=0)
    expected_audio_channel_layout: str | None = None
    source_start: float = Field(default=0.0, ge=0.0)
    frame_timelines: tuple[FrameTimeline, ...] = ()
    frame_count_tolerance: int = Field(default=0, ge=0)
    expect: QcExpectations | None = None
    flicker_ydif: float = Field(default=10.0, gt=0.0)
    flicker_fraction: float = Field(default=0.25, ge=0.0, le=1.0)
    flicker_source_ratio: float = Field(default=2.0, ge=1.0)
    audio_silence_lufs: float = Field(default=-50.0, le=0.0)
    audio_peak_dbfs: float = Field(default=-0.1, le=0.0)
