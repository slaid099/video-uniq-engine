"""Shared builders for the audio unit tests."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from video_uniq_engine.effects.params import effect_seed
from video_uniq_engine.schemas.effect.audio_params import (
    AudioBassParams,
    AudioEchoParams,
    AudioMidrangeParams,
    AudioNoiseParams,
    AudioPhaserParams,
    AudioPitchParams,
    AudioRateParams,
    AudioReverbParams,
    AudioSpectralPoisonParams,
    AudioStereoSwapParams,
    AudioStereoWidenParams,
    AudioTrebleParams,
    AudioVolumeParams,
    LoudnormParams,
)
from video_uniq_engine.schemas.effect.models import EffectContext
from video_uniq_engine.schemas.media.models import MediaInfo

__all__ = ["context", "entries_by_name", "forced_entries", "replay_main"]


def context(
    *,
    seed: int = 7,
    sample_rate: int = 48000,
    channels: int = 2,
    layout: str = "stereo",
    has_audio: bool = True,
    duration: float = 3.0,
) -> EffectContext:
    """Build an audio planning context for a synthetic source."""
    source = MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=duration,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=duration,
        audio_duration=duration if has_audio else None,
        video_streams=1,
        audio_streams=1 if has_audio else 0,
        other_streams=0,
        pix_fmt="yuv420p",
        audio_sample_rate=sample_rate if has_audio else None,
        audio_channels=channels if has_audio else None,
        audio_channel_layout=layout if has_audio else None,
    )
    return EffectContext(
        source=source,
        input_duration=duration,
        seed=seed,
        strip_fps=False,
        has_audio=has_audio,
        input_audio_duration=duration if has_audio else None,
    )


def entries_by_name(plan: Any) -> dict[str, Any]:
    """Index manifest entries by effect name."""
    return {entry.name: entry for entry in plan.applied_effects}


def forced_entries() -> tuple[tuple[str, Any], ...]:
    """Return every audio effect with all probabilistic branches forced on."""
    return (
        *_always_on(),
        *_eq(),
        *_echo_reverb(),
        *_noise_and_tools(),
        *_loudnorm_and_spectral(),
    )


def _always_on() -> tuple[tuple[str, Any], ...]:
    """Return the three always-on audio effects."""
    return (
        ("audio_pitch", AudioPitchParams(audio_pitch_min=0.9, audio_pitch_max=1.1)),
        ("audio_rate", AudioRateParams(audio_rate_min=0.9, audio_rate_max=1.1)),
        ("audio_volume", AudioVolumeParams(audio_volume_min=0.8, audio_volume_max=1.2)),
    )


def _eq() -> tuple[tuple[str, Any], ...]:
    """Return the three probability-gated EQ bands."""
    return (
        (
            "audio_bass",
            AudioBassParams(
                audio_bass_probability_min=1.0,
                audio_bass_probability_max=1.0,
                audio_bass_min=-4.0,
                audio_bass_max=4.0,
            ),
        ),
        (
            "audio_midrange",
            AudioMidrangeParams(
                audio_midrange_probability_min=1.0,
                audio_midrange_probability_max=1.0,
                audio_midrange_min=-2.0,
                audio_midrange_max=2.0,
            ),
        ),
        (
            "audio_treble",
            AudioTrebleParams(
                audio_treble_probability_min=1.0,
                audio_treble_probability_max=1.0,
                audio_treble_min=-4.0,
                audio_treble_max=4.0,
            ),
        ),
    )


def _echo_reverb() -> tuple[tuple[str, Any], ...]:
    """Return the echo/reverb mutex pair, both forced on."""
    return (
        (
            "audio_echo",
            AudioEchoParams(
                audio_echo_probability_min=1.0,
                audio_echo_probability_max=1.0,
            ),
        ),
        (
            "audio_reverb",
            AudioReverbParams(
                audio_reverb_probability_min=1.0,
                audio_reverb_probability_max=1.0,
            ),
        ),
    )


def _noise_and_tools() -> tuple[tuple[str, Any], ...]:
    """Return noise, swap, phaser and widen, all forced on."""
    return (
        (
            "audio_noise",
            AudioNoiseParams(
                audio_noise_probability_min=1.0,
                audio_noise_probability_max=1.0,
            ),
        ),
        (
            "audio_stereo_swap",
            AudioStereoSwapParams(
                audio_stereo_swap_enabled=True,
                audio_stereo_swap_probability_min=1.0,
                audio_stereo_swap_probability_max=1.0,
            ),
        ),
        (
            "audio_phaser",
            AudioPhaserParams(
                audio_phaser_probability_min=1.0,
                audio_phaser_probability_max=1.0,
            ),
        ),
        (
            "audio_stereo_widen",
            AudioStereoWidenParams(
                audio_stereo_widen_probability_min=1.0,
                audio_stereo_widen_probability_max=1.0,
            ),
        ),
    )


def _loudnorm_and_spectral() -> tuple[tuple[str, Any], ...]:
    """Return loudnorm and spectral poison, both forced on."""
    return (
        (
            "loudnorm",
            LoudnormParams(loudnorm_probability_min=1.0, loudnorm_probability_max=1.0),
        ),
        (
            "audio_spectral_poison",
            AudioSpectralPoisonParams(
                audio_spectral_poison_channel_skip_min=0.0,
                audio_spectral_poison_channel_skip_max=0.0,
            ),
        ),
    )


def _replay_eq(rng: random.Random, low: float, high: float) -> float:
    """Replay one donor probability roll followed by its gain draw."""
    assert rng.uniform(1.0, 1.0) == 1.0
    rng.random()
    return rng.uniform(low, high)


def replay_main(seed: int) -> dict[str, float | int]:
    """Replay the donor main-chain draws in their exact order."""
    rng = random.Random(effect_seed(seed, "audio"))
    expected: dict[str, float | int] = {
        "pitch": rng.uniform(0.9, 1.1),
        "rate": rng.uniform(0.9, 1.1),
        "volume": rng.uniform(0.8, 1.2),
        "bass": _replay_eq(rng, -4.0, 4.0),
        "midrange": _replay_eq(rng, -2.0, 2.0),
        "treble": _replay_eq(rng, -4.0, 4.0),
    }
    assert rng.uniform(1.0, 1.0) == 1.0
    rng.random()
    expected["echo_delay"] = rng.randint(40, 80)
    expected["echo_decay"] = rng.uniform(0.02, 0.05)
    assert rng.uniform(1.0, 1.0) == 1.0
    rng.random()
    expected["noise_level"] = rng.uniform(0.01, 0.03)
    for _ in range(3):
        assert rng.uniform(1.0, 1.0) == 1.0
        rng.random()
    expected["widen"] = rng.uniform(0.6, 1.4)
    assert rng.uniform(1.0, 1.0) == 1.0
    rng.random()
    expected["loudnorm_i"] = rng.uniform(-20.0, -14.0)
    expected["loudnorm_tp"] = rng.uniform(-2.0, -0.5)
    expected["loudnorm_lra"] = rng.uniform(7.0, 15.0)
    return expected
