"""Typed parameter models for the clean audio effect wave.

Chorus and flanger are normal audio effects with a dry/wet mix. Their
``probability`` and ``channel_skip`` fields are application gates only; they do
not scale the effect amount.
"""

from __future__ import annotations

from pydantic import Field

from video_uniq_engine.schemas.effect.range import RangeModel

__all__ = ["AudioChorusParams", "AudioFlangerParams"]


class AudioChorusParams(RangeModel):
    """Parameters of the clean ``audio_chorus`` effect."""

    audio_chorus_enabled: bool = True
    audio_chorus_probability_min: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_chorus_probability_max: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_chorus_channel_skip_min: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_chorus_channel_skip_max: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_chorus_depth_min: float = Field(default=0.4, ge=0.1, le=0.7, strict=True)
    audio_chorus_depth_max: float = Field(default=0.4, ge=0.1, le=0.7, strict=True)
    audio_chorus_rate_min: float = Field(default=1.0, ge=0.1, le=5.0, strict=True)
    audio_chorus_rate_max: float = Field(default=1.0, ge=0.1, le=5.0, strict=True)
    audio_chorus_delay_ms_min: float = Field(default=15.0, ge=5.0, le=40.0, strict=True)
    audio_chorus_delay_ms_max: float = Field(default=15.0, ge=5.0, le=40.0, strict=True)
    audio_chorus_mix_min: float = Field(default=0.3, ge=0.1, le=0.5, strict=True)
    audio_chorus_mix_max: float = Field(default=0.3, ge=0.1, le=0.5, strict=True)


class AudioFlangerParams(RangeModel):
    """Parameters of the clean ``audio_flanger`` effect.

    The short modulated delay follows the natural flanger window: depth
    ``0.1..0.7``, rate ``0.1..5.0`` Hz, base delay ``1.0..10.0`` ms, feedback
    ``0.0..0.7`` and wet mix ``0.1..0.5``.
    """

    audio_flanger_enabled: bool = True
    audio_flanger_probability_min: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_flanger_probability_max: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_flanger_channel_skip_min: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_flanger_channel_skip_max: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_flanger_depth_min: float = Field(default=0.35, ge=0.1, le=0.7, strict=True)
    audio_flanger_depth_max: float = Field(default=0.35, ge=0.1, le=0.7, strict=True)
    audio_flanger_rate_min: float = Field(default=0.5, ge=0.1, le=5.0, strict=True)
    audio_flanger_rate_max: float = Field(default=0.5, ge=0.1, le=5.0, strict=True)
    audio_flanger_delay_ms_min: float = Field(default=3.0, ge=1.0, le=10.0, strict=True)
    audio_flanger_delay_ms_max: float = Field(default=3.0, ge=1.0, le=10.0, strict=True)
    audio_flanger_feedback_min: float = Field(default=0.3, ge=0.0, le=0.7, strict=True)
    audio_flanger_feedback_max: float = Field(default=0.3, ge=0.0, le=0.7, strict=True)
    audio_flanger_mix_min: float = Field(default=0.3, ge=0.1, le=0.5, strict=True)
    audio_flanger_mix_max: float = Field(default=0.3, ge=0.1, le=0.5, strict=True)
