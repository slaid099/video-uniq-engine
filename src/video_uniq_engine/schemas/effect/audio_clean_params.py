"""Typed parameter models for the clean audio effect wave.

Chorus, flanger, compression, the spectral tilt and the stereo widener are
normal audio effects. Chorus, flanger, tilt and stereo expand have a dry/wet
mix; compression changes the original dynamics in place and stereo expand only
raises the side component. Their ``probability`` and ``channel_skip`` fields are
application gates only; they do not scale the effect amount.
"""

from __future__ import annotations

from pydantic import Field

from video_uniq_engine.schemas.effect.range import RangeModel

__all__ = [
    "AudioChorusParams",
    "AudioCompressionParams",
    "AudioEqTiltParams",
    "AudioFlangerParams",
    "AudioRoomReverbParams",
    "AudioStereoExpandParams",
]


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


class AudioCompressionParams(RangeModel):
    """Parameters of the clean ``audio_compression`` dynamics effect.

    Every range follows the natural compressor window: threshold
    ``-30.0..-5.0`` dB, ratio ``1.5..6.0``, attack ``5.0..50.0`` ms, release
    ``50.0..400.0`` ms and makeup gain ``0.0..6.0`` dB. ``probability`` and
    ``channel_skip`` are application gates only; neither changes the amount.
    """

    audio_compression_enabled: bool = True
    audio_compression_probability_min: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_compression_probability_max: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_compression_channel_skip_min: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_compression_channel_skip_max: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_compression_threshold_db_min: float = Field(default=-18.0, ge=-30.0, le=-5.0, strict=True)
    audio_compression_threshold_db_max: float = Field(default=-18.0, ge=-30.0, le=-5.0, strict=True)
    audio_compression_ratio_min: float = Field(default=3.0, ge=1.5, le=6.0, strict=True)
    audio_compression_ratio_max: float = Field(default=3.0, ge=1.5, le=6.0, strict=True)
    audio_compression_attack_ms_min: float = Field(default=10.0, ge=5.0, le=50.0, strict=True)
    audio_compression_attack_ms_max: float = Field(default=10.0, ge=5.0, le=50.0, strict=True)
    audio_compression_release_ms_min: float = Field(default=120.0, ge=50.0, le=400.0, strict=True)
    audio_compression_release_ms_max: float = Field(default=120.0, ge=50.0, le=400.0, strict=True)
    audio_compression_makeup_db_min: float = Field(default=0.0, ge=0.0, le=6.0, strict=True)
    audio_compression_makeup_db_max: float = Field(default=0.0, ge=0.0, le=6.0, strict=True)


class AudioEqTiltParams(RangeModel):
    """Parameters of the clean ``audio_eq_tilt`` spectral tilt.

    The tilt is one natural symmetric window: ``-6.0..+6.0`` dB around the
    pivot, where positive means brighter and negative means warmer. The pivot
    sits at ``200..4000`` Hz and the wet share at ``0.1..1.0``;
    ``probability`` and ``channel_skip`` are application gates only.
    """

    audio_eq_tilt_enabled: bool = True
    audio_eq_tilt_probability_min: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_eq_tilt_probability_max: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_eq_tilt_channel_skip_min: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_eq_tilt_channel_skip_max: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_eq_tilt_tilt_db_min: float = Field(default=0.0, ge=-6.0, le=6.0, strict=True)
    audio_eq_tilt_tilt_db_max: float = Field(default=0.0, ge=-6.0, le=6.0, strict=True)
    audio_eq_tilt_pivot_hz_min: float = Field(default=1000.0, ge=200.0, le=4000.0, strict=True)
    audio_eq_tilt_pivot_hz_max: float = Field(default=1000.0, ge=200.0, le=4000.0, strict=True)
    audio_eq_tilt_mix_min: float = Field(default=1.0, ge=0.1, le=1.0, strict=True)
    audio_eq_tilt_mix_max: float = Field(default=1.0, ge=0.1, le=1.0, strict=True)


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


class AudioRoomReverbParams(RangeModel):
    """Parameters of the clean ``audio_room_reverb`` small-room reverb.

    ``decay`` is how fast the early reflections fade and therefore how long the
    natural room tail is (``0.1..0.6``), ``pre_delay_ms`` is the gap before the
    first reflection (``5.0..60.0`` ms) and ``mix`` is the wet share of the
    dry/wet balance (``0.1..0.4``) so the original track stays dominant. The
    tail is built from FFmpeg's own multi-tap echo, never from an external
    impulse or a noise source, and ``probability``/``channel_skip`` are
    application gates only; neither changes the reverb amount.
    """

    audio_room_reverb_enabled: bool = True
    audio_room_reverb_probability_min: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_room_reverb_probability_max: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_room_reverb_channel_skip_min: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_room_reverb_channel_skip_max: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_room_reverb_decay_min: float = Field(default=0.3, ge=0.1, le=0.6, strict=True)
    audio_room_reverb_decay_max: float = Field(default=0.3, ge=0.1, le=0.6, strict=True)
    audio_room_reverb_pre_delay_ms_min: float = Field(default=20.0, ge=5.0, le=60.0, strict=True)
    audio_room_reverb_pre_delay_ms_max: float = Field(default=20.0, ge=5.0, le=60.0, strict=True)
    audio_room_reverb_mix_min: float = Field(default=0.25, ge=0.1, le=0.4, strict=True)
    audio_room_reverb_mix_max: float = Field(default=0.25, ge=0.1, le=0.4, strict=True)


class AudioStereoExpandParams(RangeModel):
    """Parameters of the clean ``audio_stereo_expand`` mid/side widener.

    ``width`` is the extra side gain over the source: the mid component stays
    at unity and the side component is multiplied by ``1 + width``, so ``0.0``
    is an exact identity and the natural ceiling ``0.6`` widens the side by
    about 4 dB. ``mix`` is the wet share of the dry/wet crossfade and stays in
    ``0.1..0.5`` so the original centre always dominates. ``probability`` and
    ``channel_skip`` are application gates only; neither changes the amount.
    """

    audio_stereo_expand_enabled: bool = True
    audio_stereo_expand_probability_min: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_stereo_expand_probability_max: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_stereo_expand_channel_skip_min: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_stereo_expand_channel_skip_max: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_stereo_expand_width_min: float = Field(default=0.3, ge=0.0, le=0.6, strict=True)
    audio_stereo_expand_width_max: float = Field(default=0.3, ge=0.0, le=0.6, strict=True)
    audio_stereo_expand_mix_min: float = Field(default=0.3, ge=0.1, le=0.5, strict=True)
    audio_stereo_expand_mix_max: float = Field(default=0.3, ge=0.1, le=0.5, strict=True)
