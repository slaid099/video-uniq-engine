"""Typed parameter models for the timeline effect wave.

Names, defaults and bounds follow ``video_uniq.config``. The time-trim model
keeps both donor interval modes: absolute seconds when the matching
``*_seconds_max`` is positive, otherwise a fraction of the input duration.
"""

from __future__ import annotations

from pydantic import Field

from video_uniq_engine.schemas.effect.range import RangeModel

__all__ = [
    "FrameBlendParams",
    "FrameGhostingParams",
    "FrameRepeatParams",
    "SpeedParams",
    "TimeTrimParams",
]


class SpeedParams(RangeModel):
    """Parameters of ``speed`` (donor playback factor range)."""

    speed_enabled: bool = True
    speed_min: float = Field(default=0.80, ge=0.1, le=3.0)
    speed_max: float = Field(default=1.20, ge=0.1, le=3.0)


class FrameBlendParams(RangeModel):
    """Parameters of ``frame_blend`` (donor probability and opacity)."""

    frame_blend_enabled: bool = True
    frame_blend_probability_min: float = Field(default=0.3, ge=0.0, le=1.0)
    frame_blend_probability_max: float = Field(default=0.7, ge=0.0, le=1.0)
    frame_blend_opacity_min: float = Field(default=0.3, ge=0.0, le=1.0)
    frame_blend_opacity_max: float = Field(default=0.5, ge=0.0, le=1.0)


class FrameRepeatParams(RangeModel):
    """Parameters of ``frame_repeat`` (donor probability)."""

    frame_repeat_enabled: bool = True
    frame_repeat_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    frame_repeat_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)


class FrameGhostingParams(RangeModel):
    """Parameters of ``frame_ghosting`` (donor skip threshold and opacity)."""

    frame_ghosting_enabled: bool = True
    frame_ghosting_channel_skip_min: float = Field(default=0.3, ge=0.0, le=1.0)
    frame_ghosting_channel_skip_max: float = Field(default=0.5, ge=0.0, le=1.0)
    frame_ghosting_opacity_min: float = Field(default=0.05, ge=0.0, le=1.0)
    frame_ghosting_opacity_max: float = Field(default=0.15, ge=0.0, le=1.0)


class TimeTrimParams(RangeModel):
    """Parameters of ``time_trim`` (donor seconds and fraction ranges)."""

    time_trim_enabled: bool = True
    time_trim_start_seconds_min: float = Field(default=0.25, ge=0.0, le=60.0)
    time_trim_start_seconds_max: float = Field(default=0.50, ge=0.0, le=60.0)
    time_trim_end_seconds_min: float = Field(default=0.25, ge=0.0, le=60.0)
    time_trim_end_seconds_max: float = Field(default=0.50, ge=0.0, le=60.0)
    time_trim_start_intensity_min: float = Field(default=0.007, ge=0.0, le=1.0)
    time_trim_start_intensity_max: float = Field(default=0.017, ge=0.0, le=1.0)
    time_trim_end_intensity_min: float = Field(default=0.007, ge=0.0, le=1.0)
    time_trim_end_intensity_max: float = Field(default=0.017, ge=0.0, le=1.0)
