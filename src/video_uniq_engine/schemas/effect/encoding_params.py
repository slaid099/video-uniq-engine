"""Typed parameter model of the configurable output ``encoding`` effect."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from video_uniq_engine.schemas.effect.range import RangeModel

__all__ = ["X264_PRESETS", "EncodingParams", "X264Preset"]

X264Preset = Literal[
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
    "placebo",
]
X264_PRESETS: tuple[X264Preset, ...] = (
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
    "placebo",
)


class EncodingParams(RangeModel):
    """Parameters of ``encoding``: libx264 CRF/preset, AAC bitrate and faststart.

    The CRF and AAC bitrate fields are flat ``*_min``/``*_max`` ranges so a
    profile may pin one value (``min == max``) or let the job seed select a
    point inside the range. The encoder stays libx264 and the container MP4.
    """

    crf_min: int = Field(default=18, ge=0, le=51, strict=True)
    crf_max: int = Field(default=18, ge=0, le=51, strict=True)
    preset: X264Preset = "veryfast"
    audio_bitrate_min: int = Field(default=192, ge=64, le=320, strict=True)
    audio_bitrate_max: int = Field(default=192, ge=64, le=320, strict=True)
    faststart: bool = Field(default=True, strict=True)
