"""Effect-declared QC expectations: timing, geometry and audio presence."""

from __future__ import annotations

import math
from typing import Literal, Self, TypeGuard

from pydantic import Field, model_validator

from video_uniq_engine.schemas.common.models import StrictModel

__all__ = [
    "CAP_HIT_RATIO",
    "DEFAULT_MAX_OUTPUT_BYTES",
    "MAX_SIZE_RATIO",
    "FrameTimeline",
    "Geometry",
    "OutputColor",
    "QcExpectations",
    "QcProfile",
    "SolidWindow",
    "is_positive_int",
    "output_size_facts",
    "output_size_limit",
    "output_size_verdict",
    "size_details",
    "validated_max_output_bytes",
]

DEFAULT_MAX_OUTPUT_BYTES = 50_000_000
"""External output cap used when a caller passes no explicit limit."""

MAX_SIZE_RATIO = 2
"""Internal policy multiplier: a copy may not reach twice its source size."""

CAP_HIT_RATIO = 0.95
"""Share of the limit at which a report flags that the cap was nearly hit."""


def is_positive_int(value: object) -> TypeGuard[int]:
    """Return whether a value is a real positive integer, never a bool."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def output_size_limit(max_output_bytes: int, source_size_bytes: int) -> int:
    """Return ``min(max_output_bytes, 2 * source_size_bytes)``.

    ``max_output_bytes`` is the external byte cap; the doubled source size is
    the internal policy that keeps a copy close to its own source. Both inputs
    must be positive integers, so an unreadable value fails instead of passing.
    """
    if not is_positive_int(max_output_bytes):
        raise ValueError("max_output_bytes must be a positive integer")
    if not is_positive_int(source_size_bytes):
        raise ValueError("source_size_bytes must be a positive integer")
    return min(max_output_bytes, MAX_SIZE_RATIO * source_size_bytes)


def output_size_facts(
    *,
    actual_size_bytes: int | None,
    source_size_bytes: int | None,
    max_output_bytes: int,
    max_output_bytes_source: str,
) -> dict[str, int | float | bool | str | None]:
    """Return the measured size facts shared by QC, errors and reports.

    The limit is reported only when both the cap and the source size are
    readable; a missing value never hides an unreadable size. The cap-hit flag
    marks a size at or above 95 percent of the limit and is not a failure.
    """
    limit = (
        output_size_limit(max_output_bytes, source_size_bytes)
        if is_positive_int(max_output_bytes) and is_positive_int(source_size_bytes)
        else None
    )
    measured = (
        actual_size_bytes
        if isinstance(actual_size_bytes, int) and not isinstance(actual_size_bytes, bool)
        else None
    )
    ratio = (
        measured / source_size_bytes
        if measured is not None
        and measured > 0
        and isinstance(source_size_bytes, int)
        and not isinstance(source_size_bytes, bool)
        and source_size_bytes > 0
        else None
    )
    cap_hit = (
        limit is not None
        and measured is not None
        and measured >= 0
        and measured * 100 >= CAP_HIT_RATIO * 100 * limit
    )
    return {
        "actual_size_bytes": actual_size_bytes,
        "source_size_bytes": source_size_bytes,
        "max_output_bytes": max_output_bytes,
        "max_output_bytes_source": max_output_bytes_source,
        "limit_bytes": limit,
        "ratio_to_source": ratio,
        "cap_hit": cap_hit,
    }


def size_details(facts: dict[str, int | float | bool | str | None]) -> str:
    """Format the measured size facts into one human-readable line."""
    ratio = facts["ratio_to_source"]
    ratio_text = "unknown" if ratio is None else f"{ratio:.3f}x"
    return (
        f"actual {facts['actual_size_bytes']} B, source {facts['source_size_bytes']} B, "
        f"max {facts['max_output_bytes']} B ({facts['max_output_bytes_source']}), "
        f"limit {facts['limit_bytes']} B, ratio {ratio_text}, "
        f"cap_hit {facts['cap_hit']}"
    )


def output_size_verdict(
    *,
    actual_size_bytes: int | None,
    source_size_bytes: int | None,
    max_output_bytes: int,
    max_output_bytes_source: str,
) -> tuple[dict[str, int | float | bool | str | None], str | None]:
    """Return the measured facts and the size failure code, or ``None``.

    Only a strictly smaller file passes. An unreadable actual or source size
    fails closed with ``output_size_unreadable``; a size at or above the limit
    fails with ``output_too_large``.
    """
    facts = output_size_facts(
        actual_size_bytes=actual_size_bytes,
        source_size_bytes=source_size_bytes,
        max_output_bytes=max_output_bytes,
        max_output_bytes_source=max_output_bytes_source,
    )
    limit = facts["limit_bytes"]
    actual = facts["actual_size_bytes"]
    if not is_positive_int(limit) or not is_positive_int(actual):
        return facts, "output_size_unreadable"
    return facts, None if actual < limit else "output_too_large"


def validated_max_output_bytes(value: object) -> int | None:
    """Return ``None`` or a validated explicit cap, raising on invalid input.

    A caller that passes no cap keeps the engine default. Any other value must
    be a positive integer; there is deliberately no upper bound.
    """
    if value is None:
        return None
    if not is_positive_int(value):
        raise ValueError("max_output_bytes must be a positive integer")
    return value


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
    """

    source_fps: float = Field(gt=0.0)
    output_fps: float = Field(gt=0.0)
    drop_first: bool = False
    block: int = Field(default=0, ge=0)
    frame_map: tuple[int, ...] = ()

    @model_validator(mode="after")
    def _validate_mapping(self) -> Self:
        """Require a complete, non-negative map for every repeating block."""
        if self.block == 0 and self.frame_map:
            raise ValueError("frame map requires a positive block length")
        if self.block > 0 and len(self.frame_map) != self.block:
            raise ValueError("frame map length must equal the block length")
        if any(index < 0 or index >= self.block for index in self.frame_map):
            raise ValueError("frame map index must stay inside its block")
        return self

    def map_time(self, time: float) -> float:
        """Return the source-timeline timestamp of one output timestamp."""
        frame = max(0, math.floor(time * self.output_fps + 1e-9))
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
    """QC expectations declared by one effect plan.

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
