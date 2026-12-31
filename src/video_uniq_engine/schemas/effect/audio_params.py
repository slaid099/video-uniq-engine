"""Typed parameter models for the audio effect wave.

Defaults and working ranges follow the donor ``video_uniq.config`` audio
section. The technical ``ge``/``le`` bounds are wider than the donor defaults
on purpose: they describe what FFmpeg can represent, while the defaults are the
working ranges a profile gets when it does not override them.
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from video_uniq_engine.schemas.effect.range import RangeModel

__all__ = [
    "AudioBassParams",
    "AudioChorusParams",
    "AudioEchoParams",
    "AudioFlangerParams",
    "AudioMidrangeParams",
    "AudioModulationParams",
    "AudioNoiseParams",
    "AudioPhaserParams",
    "AudioPitchParams",
    "AudioQuietBedParams",
    "AudioRateParams",
    "AudioReplaceParams",
    "AudioReverbParams",
    "AudioSpectralPoisonParams",
    "AudioStereoSwapParams",
    "AudioStereoWidenParams",
    "AudioTimeWarpParams",
    "AudioTrebleParams",
    "AudioVolumeParams",
    "LoudnormParams",
]


class AudioPitchParams(RangeModel):
    """Parameters of the always-on ``audio_pitch`` effect."""

    audio_pitch_enabled: bool = True
    audio_pitch_min: float = Field(default=0.93, ge=0.5, le=2.0)
    audio_pitch_max: float = Field(default=1.07, ge=0.5, le=2.0)


class AudioRateParams(RangeModel):
    """Parameters of the always-on ``audio_rate`` resampling effect."""

    audio_rate_enabled: bool = True
    audio_rate_min: float = Field(default=0.88, ge=0.1, le=3.0)
    audio_rate_max: float = Field(default=1.12, ge=0.1, le=3.0)


class AudioVolumeParams(RangeModel):
    """Parameters of the always-on ``audio_volume`` gain effect."""

    audio_volume_enabled: bool = True
    audio_volume_min: float = Field(default=0.75, ge=0.0, le=3.0)
    audio_volume_max: float = Field(default=1.25, ge=0.0, le=3.0)


class AudioBassParams(RangeModel):
    """Parameters of the probabilistic ``audio_bass`` shelf."""

    audio_bass_enabled: bool = True
    audio_bass_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_bass_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    audio_bass_min: float = Field(default=-5.0, ge=-20.0, le=20.0)
    audio_bass_max: float = Field(default=5.0, ge=-20.0, le=20.0)
    audio_bass_frequency: float = Field(default=100.0, ge=20.0, le=20000.0)


class AudioMidrangeParams(RangeModel):
    """Parameters of the probabilistic ``audio_midrange`` equalizer."""

    audio_midrange_enabled: bool = True
    audio_midrange_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_midrange_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    audio_midrange_min: float = Field(default=-3.0, ge=-20.0, le=20.0)
    audio_midrange_max: float = Field(default=3.0, ge=-20.0, le=20.0)
    audio_midrange_frequency: float = Field(default=1000.0, ge=20.0, le=20000.0)
    audio_midrange_q: float = Field(default=1.0, ge=0.1, le=10.0)


class AudioTrebleParams(RangeModel):
    """Parameters of the probabilistic ``audio_treble`` shelf."""

    audio_treble_enabled: bool = True
    audio_treble_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_treble_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    audio_treble_min: float = Field(default=-5.0, ge=-20.0, le=20.0)
    audio_treble_max: float = Field(default=5.0, ge=-20.0, le=20.0)
    audio_treble_frequency: float = Field(default=3000.0, ge=20.0, le=20000.0)


class AudioEchoParams(RangeModel):
    """Parameters of the probabilistic ``audio_echo`` delay."""

    audio_echo_enabled: bool = True
    audio_echo_probability_min: float = Field(default=0.15, ge=0.0, le=1.0)
    audio_echo_probability_max: float = Field(default=0.3, ge=0.0, le=1.0)
    audio_echo_delay_min: int = Field(default=40, ge=0, le=10000)
    audio_echo_delay_max: int = Field(default=80, ge=0, le=10000)
    audio_echo_decay_min: float = Field(default=0.02, ge=0.0, le=1.0)
    audio_echo_decay_max: float = Field(default=0.05, ge=0.0, le=1.0)
    audio_echo_in_gain: float = Field(default=0.5, ge=0.0, le=1.0)
    audio_echo_out_gain: float = Field(default=0.8, ge=0.0, le=1.0)


class AudioReverbParams(RangeModel):
    """Parameters of the probabilistic ``audio_reverb`` delay."""

    audio_reverb_enabled: bool = True
    audio_reverb_probability_min: float = Field(default=0.05, ge=0.0, le=1.0)
    audio_reverb_probability_max: float = Field(default=0.15, ge=0.0, le=1.0)
    audio_reverb_delay_min: int = Field(default=80, ge=0, le=10000)
    audio_reverb_delay_max: int = Field(default=150, ge=0, le=10000)
    audio_reverb_decay_min: float = Field(default=0.05, ge=0.0, le=1.0)
    audio_reverb_decay_max: float = Field(default=0.1, ge=0.0, le=1.0)
    audio_reverb_in_gain: float = Field(default=0.8, ge=0.0, le=1.0)
    audio_reverb_out_gain: float = Field(default=0.9, ge=0.0, le=1.0)


class AudioNoiseParams(RangeModel):
    """Parameters of the probabilistic, explicitly seeded ``audio_noise``."""

    audio_noise_enabled: bool = True
    audio_noise_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_noise_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    audio_noise_level_min: float = Field(default=0.01, ge=0.0, le=0.1)
    audio_noise_level_max: float = Field(default=0.03, ge=0.0, le=0.1)
    audio_noise_color: Literal["white", "pink"] = "white"


class AudioStereoSwapParams(RangeModel):
    """Parameters of the donor-default-off left/right channel swap."""

    audio_stereo_swap_enabled: bool = False
    audio_stereo_swap_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_stereo_swap_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)


class AudioPhaserParams(RangeModel):
    """Parameters of the probabilistic ``audio_phaser`` effect."""

    audio_phaser_enabled: bool = True
    audio_phaser_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_phaser_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)


class AudioStereoWidenParams(RangeModel):
    """Parameters of the stereo-only ``audio_stereo_widen`` effect."""

    audio_stereo_widen_enabled: bool = True
    audio_stereo_widen_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_stereo_widen_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    audio_stereo_widen_min: float = Field(default=0.6, ge=0.0, le=10.0)
    audio_stereo_widen_max: float = Field(default=1.4, ge=0.0, le=10.0)


class AudioTimeWarpParams(RangeModel):
    """Parameters of the clean short-window ``audio_time_warp`` effect.

    ``strength`` is the warp amount: ``0.0`` keeps the source audio and a
    larger value shortens the reordered windows. ``probability`` is only an
    application gate and never changes the amount.
    """

    audio_time_warp_enabled: bool = True
    audio_time_warp_probability_min: float = Field(default=1.0, ge=0.0, le=1.0)
    audio_time_warp_probability_max: float = Field(default=1.0, ge=0.0, le=1.0)
    audio_time_warp_strength_min: float = Field(default=0.5, ge=0.0, le=1.0, strict=True)
    audio_time_warp_strength_max: float = Field(default=0.5, ge=0.0, le=1.0, strict=True)


class AudioQuietBedParams(RangeModel):
    """Parameters of the clean ``audio_quiet_bed`` music pad.

    ``level`` mixes against the original at ``1.0``; ``probability`` is a gate.
    """

    audio_quiet_bed_enabled: bool = True
    audio_quiet_bed_probability_min: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_quiet_bed_probability_max: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_quiet_bed_level_min: float = Field(default=0.175, ge=0.10, le=0.25, strict=True)
    audio_quiet_bed_level_max: float = Field(default=0.175, ge=0.10, le=0.25, strict=True)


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
    ``0.0..0.7`` and wet mix ``0.1..0.5``. ``probability`` and ``channel_skip``
    are application gates only; neither changes the flanger amount.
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


class AudioModulationParams(RangeModel):
    """Parameters of the clean ``audio_modulation`` effect.

    Every range follows the natural hearing window of the 360 Uniquizer
    chorus/flanger/vibrato/tremolo/delay/compression set: depth ``0.1..0.7``,
    rate ``0.5..8.0`` Hz, echo decay ``0.0..0.6``, reverb room ``0.0..0.7`` and
    compression ratio ``2.0..6.0``. ``probability`` and ``channel_skip`` are
    application gates only; neither changes the modulation amount.
    """

    audio_modulation_enabled: bool = True
    audio_modulation_probability_min: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_modulation_probability_max: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_modulation_channel_skip_min: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_modulation_channel_skip_max: float = Field(default=0.0, ge=0.0, le=1.0, strict=True)
    audio_modulation_depth_min: float = Field(default=0.4, ge=0.1, le=0.7, strict=True)
    audio_modulation_depth_max: float = Field(default=0.4, ge=0.1, le=0.7, strict=True)
    audio_modulation_rate_min: float = Field(default=4.0, ge=0.5, le=8.0, strict=True)
    audio_modulation_rate_max: float = Field(default=4.0, ge=0.5, le=8.0, strict=True)
    audio_modulation_echo_decay_min: float = Field(default=0.3, ge=0.0, le=0.6, strict=True)
    audio_modulation_echo_decay_max: float = Field(default=0.3, ge=0.0, le=0.6, strict=True)
    audio_modulation_reverb_room_min: float = Field(default=0.3, ge=0.0, le=0.7, strict=True)
    audio_modulation_reverb_room_max: float = Field(default=0.3, ge=0.0, le=0.7, strict=True)
    audio_modulation_compression_ratio_min: float = Field(default=3.0, ge=2.0, le=6.0, strict=True)
    audio_modulation_compression_ratio_max: float = Field(default=3.0, ge=2.0, le=6.0, strict=True)


class LoudnormParams(RangeModel):
    """Parameters of the one-pass ``loudnorm`` normalization."""

    loudnorm_enabled: bool = True
    loudnorm_probability_min: float = Field(default=0.85, ge=0.0, le=1.0)
    loudnorm_probability_max: float = Field(default=1.0, ge=0.0, le=1.0)
    loudnorm_i_min: float = Field(default=-20.0, ge=-40.0, le=0.0)
    loudnorm_i_max: float = Field(default=-14.0, ge=-40.0, le=0.0)
    loudnorm_tp_min: float = Field(default=-2.0, ge=-9.0, le=0.0)
    loudnorm_tp_max: float = Field(default=-0.5, ge=-9.0, le=0.0)
    loudnorm_lra_min: float = Field(default=7.0, ge=0.0, le=20.0)
    loudnorm_lra_max: float = Field(default=15.0, ge=0.0, le=20.0)


class AudioSpectralPoisonParams(RangeModel):
    """Parameters of the inaudible ``audio_spectral_poison`` noise."""

    audio_spectral_poison_enabled: bool = True
    audio_spectral_poison_channel_skip_min: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_spectral_poison_channel_skip_max: float = Field(default=0.4, ge=0.0, le=1.0)
    audio_spectral_poison_freq_min: float = Field(default=17000.0, ge=1000.0, le=24000.0)
    audio_spectral_poison_freq_max: float = Field(default=19000.0, ge=1000.0, le=24000.0)
    audio_spectral_poison_noise_level_min: float = Field(default=0.001, ge=0.0, le=0.1)
    audio_spectral_poison_noise_level_max: float = Field(default=0.015, ge=0.0, le=0.1)


class AudioReplaceParams(RangeModel):
    """Parameters of the deterministic external ``audio_replace`` pre-pass.

    ``strength`` is the mix weight of the replacement asset, not a probability:
    ``1.0`` keeps the donor full replacement, ``0.0`` keeps the source audio and
    a value in between mixes both tracks. The probability and channel-skip
    ranges remain the only application gates.
    """

    audio_replace_enabled: bool = True
    audio_replace_dir: str = Field(default="audio", min_length=1)
    audio_replace_probability_min: float = Field(default=0.3, ge=0.0, le=1.0)
    audio_replace_probability_max: float = Field(default=0.7, ge=0.0, le=1.0)
    audio_replace_channel_skip_min: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_replace_channel_skip_max: float = Field(default=0.4, ge=0.0, le=1.0)
    audio_replace_strength_min: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_replace_strength_max: float = Field(default=1.0, ge=0.0, le=1.0, strict=True)
    audio_replace_required: bool = False

    @field_validator("audio_replace_dir")
    @classmethod
    def _validate_dir(cls, value: str) -> str:
        """Require one safe directory relative to an engine asset root."""
        if not value or "\\" in value:
            raise ValueError("asset directory must be a relative POSIX path")
        path = PurePosixPath(value)
        if path.is_absolute() or not path.parts:
            raise ValueError("asset directory must be relative to an asset root")
        if any(part in {"", ".", ".."} for part in path.parts):
            raise ValueError("asset directory must not contain traversal segments")
        return path.as_posix()

    @model_validator(mode="after")
    def _validate_required_pool(self) -> Self:
        """A required replacement must be allowed to reach the asset pool."""
        if self.audio_replace_required and not self.audio_replace_enabled:
            raise ValueError("required audio replacement cannot be disabled")
        return self
