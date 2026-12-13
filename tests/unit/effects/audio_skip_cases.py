"""Skip-branch builders for the audio unit tests."""

from __future__ import annotations

from typing import Any

from video_uniq_engine.schemas.effect.audio_params import (
    AudioBassParams,
    AudioEchoParams,
    AudioMidrangeParams,
    AudioNoiseParams,
    AudioPhaserParams,
    AudioPitchParams,
    AudioRateParams,
    AudioSpectralPoisonParams,
    AudioStereoSwapParams,
    AudioStereoWidenParams,
    AudioTrebleParams,
    AudioVolumeParams,
    LoudnormParams,
)

__all__ = ["skip_entries"]


def skip_entries() -> tuple[tuple[str, Any], ...]:
    """Return every probabilistic branch forced to skip and always-on off."""
    return (
        *_skip_always_on(),
        *_skip_eq(),
        *_skip_branches(),
        *_skip_tools(),
        *_skip_loudnorm_spectral(),
    )


def _skip_always_on() -> tuple[tuple[str, Any], ...]:
    """Return the always-on effects disabled by their typed flags."""
    return (
        ("audio_pitch", AudioPitchParams(audio_pitch_enabled=False)),
        ("audio_rate", AudioRateParams(audio_rate_enabled=False)),
        ("audio_volume", AudioVolumeParams(audio_volume_enabled=False)),
    )


def _skip_eq() -> tuple[tuple[str, Any], ...]:
    """Return the EQ bands with a zero probability range."""
    return (
        (
            "audio_bass",
            AudioBassParams(
                audio_bass_probability_min=0.0,
                audio_bass_probability_max=0.0,
            ),
        ),
        (
            "audio_midrange",
            AudioMidrangeParams(
                audio_midrange_probability_min=0.0,
                audio_midrange_probability_max=0.0,
            ),
        ),
        (
            "audio_treble",
            AudioTrebleParams(
                audio_treble_probability_min=0.0,
                audio_treble_probability_max=0.0,
            ),
        ),
    )


def _skip_branches() -> tuple[tuple[str, Any], ...]:
    """Return echo and noise with a zero probability range."""
    return (
        (
            "audio_echo",
            AudioEchoParams(
                audio_echo_probability_min=0.0,
                audio_echo_probability_max=0.0,
            ),
        ),
        (
            "audio_noise",
            AudioNoiseParams(
                audio_noise_probability_min=0.0,
                audio_noise_probability_max=0.0,
            ),
        ),
    )


def _skip_tools() -> tuple[tuple[str, Any], ...]:
    """Return swap, phaser and widen with a zero probability range."""
    return (
        (
            "audio_stereo_swap",
            AudioStereoSwapParams(
                audio_stereo_swap_enabled=True,
                audio_stereo_swap_probability_min=0.0,
                audio_stereo_swap_probability_max=0.0,
            ),
        ),
        (
            "audio_phaser",
            AudioPhaserParams(
                audio_phaser_probability_min=0.0,
                audio_phaser_probability_max=0.0,
            ),
        ),
        (
            "audio_stereo_widen",
            AudioStereoWidenParams(
                audio_stereo_widen_probability_min=0.0,
                audio_stereo_widen_probability_max=0.0,
            ),
        ),
    )


def _skip_loudnorm_spectral() -> tuple[tuple[str, Any], ...]:
    """Return loudnorm and spectral with their skip branches forced."""
    return (
        (
            "loudnorm",
            LoudnormParams(loudnorm_probability_min=0.0, loudnorm_probability_max=0.0),
        ),
        (
            "audio_spectral_poison",
            AudioSpectralPoisonParams(
                audio_spectral_poison_channel_skip_min=1.0,
                audio_spectral_poison_channel_skip_max=1.0,
            ),
        ),
    )
