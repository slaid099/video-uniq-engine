"""Donor-order draws for the main audio chain.

Pitch, rate, volume, noise, stereo tools and loudnorm consume the shared donor
``seed + 250`` stream. EQ and echo/reverb live in ``audio_eq`` so every module
stays inside the engine file-size limit. The functions here resolve parameters
and one filter fragment; graph assembly lives in ``audio_graph``.
"""

from __future__ import annotations

import random

from video_uniq_engine.effects.audio_spectral import draw_spectral_poison
from video_uniq_engine.effects.params import effect_seed, ffmpeg_seed
from video_uniq_engine.schemas.effect.audio_models import (
    AudioDraw,
    NoisePlan,
    SpectralDraw,
)
from video_uniq_engine.schemas.effect.audio_params import (
    AudioNoiseParams,
    AudioPhaserParams,
    AudioPitchParams,
    AudioRateParams,
    AudioSpectralPoisonParams,
    AudioStereoSwapParams,
    AudioStereoWidenParams,
    AudioVolumeParams,
    LoudnormParams,
)

__all__ = [
    "AudioDraw",
    "draw_gates",
    "draw_loudnorm",
    "draw_noise",
    "draw_phaser",
    "draw_pitch",
    "draw_rate",
    "draw_spectral",
    "draw_stereo_swap",
    "draw_stereo_widen",
    "draw_volume",
]


def draw_pitch(params: AudioPitchParams, rng: random.Random, *, sample_rate: int) -> AudioDraw:
    """Draw the donor pitch ratio and the matching tempo compensation."""
    if not params.audio_pitch_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    ratio = rng.uniform(params.audio_pitch_min, params.audio_pitch_max)
    tempo = 1.0 / ratio
    return AudioDraw(
        filter=(f"asetrate={sample_rate}*{ratio:.6f},atempo={tempo:.6f},aresample={sample_rate}"),
        resolved={"pitch_ratio": round(ratio, 6), "tempo": round(tempo, 6)},
        applied=True,
    )


def draw_rate(params: AudioRateParams, rng: random.Random, *, sample_rate: int) -> AudioDraw:
    """Draw the donor resampling factor."""
    if not params.audio_rate_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    rate = rng.uniform(params.audio_rate_min, params.audio_rate_max)
    return AudioDraw(
        filter=f"asetrate={sample_rate}*{rate:.6f},aresample={sample_rate}",
        resolved={"rate": round(rate, 6)},
        applied=True,
    )


def draw_volume(params: AudioVolumeParams, rng: random.Random) -> AudioDraw:
    """Draw the donor linear gain."""
    if not params.audio_volume_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    volume = rng.uniform(params.audio_volume_min, params.audio_volume_max)
    return AudioDraw(
        filter=f"volume={volume:.6f}",
        resolved={"volume": round(volume, 6)},
        applied=True,
    )


def draw_noise(
    params: AudioNoiseParams,
    rng: random.Random,
    *,
    seed: int,
    sample_rate: int,
    channel_layout: str,
    duration: float,
) -> AudioDraw:
    """Draw the noise probability and level; the source itself is seeded."""
    if not params.audio_noise_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    probability, roll = _probability(
        rng,
        params.audio_noise_probability_min,
        params.audio_noise_probability_max,
    )
    resolved = {"probability": round(probability, 6), "roll": round(roll, 6)}
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip")
    level = rng.uniform(params.audio_noise_level_min, params.audio_noise_level_max)
    noise = NoisePlan(
        level=level,
        seed=ffmpeg_seed(effect_seed(seed, "audio")),
        sample_rate=sample_rate,
        channel_layout=channel_layout,
        duration=duration,
        color=params.audio_noise_color,
    )
    resolved.update(level=round(level, 6), seed=noise.seed)
    return AudioDraw(resolved=resolved, applied=True, noise=noise)


def draw_stereo_swap(params: AudioStereoSwapParams, rng: random.Random) -> AudioDraw:
    """Draw the donor default-off L/R swap."""
    if not params.audio_stereo_swap_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    probability, roll = _probability(
        rng,
        params.audio_stereo_swap_probability_min,
        params.audio_stereo_swap_probability_max,
    )
    resolved = {"probability": round(probability, 6), "roll": round(roll, 6)}
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip")
    return AudioDraw(
        filter="aformat=channel_layouts=stereo,channelmap=map=0-1|1-0:channel_layout=stereo",
        resolved=resolved,
        applied=True,
    )


def draw_phaser(params: AudioPhaserParams, rng: random.Random) -> AudioDraw:
    """Draw the donor phaser probability."""
    if not params.audio_phaser_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    probability, roll = _probability(
        rng,
        params.audio_phaser_probability_min,
        params.audio_phaser_probability_max,
    )
    resolved = {"probability": round(probability, 6), "roll": round(roll, 6)}
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip")
    return AudioDraw(filter="aphaser", resolved=resolved, applied=True)


def draw_stereo_widen(
    params: AudioStereoWidenParams,
    rng: random.Random,
    *,
    channels: int | None,
) -> AudioDraw:
    """Draw the stereo-only widening amount; never convert mono implicitly."""
    if not params.audio_stereo_widen_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    probability, roll = _probability(
        rng,
        params.audio_stereo_widen_probability_min,
        params.audio_stereo_widen_probability_max,
    )
    resolved = {"probability": round(probability, 6), "roll": round(roll, 6)}
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip")
    amount = rng.uniform(params.audio_stereo_widen_min, params.audio_stereo_widen_max)
    resolved["multiplier"] = round(amount, 6)
    if channels is not None and channels < 2:
        return AudioDraw(resolved=resolved, reason="mono_source")
    if channels is not None and channels > 2:
        return AudioDraw(resolved=resolved, reason="stereo_only")
    return AudioDraw(
        filter=(f"extrastereo=m={amount:.6f},alimiter=limit=0.70:level=0:latency=1"),
        resolved=resolved,
        applied=True,
    )


def draw_loudnorm(params: LoudnormParams, rng: random.Random) -> AudioDraw:
    """Draw the donor one-pass loudnorm probability and targets."""
    if not params.loudnorm_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    probability, roll = _probability(
        rng,
        params.loudnorm_probability_min,
        params.loudnorm_probability_max,
    )
    resolved = {"probability": round(probability, 6), "roll": round(roll, 6)}
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip")
    target_i = rng.uniform(params.loudnorm_i_min, params.loudnorm_i_max)
    target_tp = rng.uniform(params.loudnorm_tp_min, params.loudnorm_tp_max)
    target_lra = rng.uniform(params.loudnorm_lra_min, params.loudnorm_lra_max)
    resolved.update(
        i=round(target_i, 6),
        tp=round(target_tp, 6),
        lra=round(target_lra, 6),
    )
    return AudioDraw(
        filter=f"loudnorm=I={target_i:.1f}:TP={target_tp:.1f}:LRA={target_lra:.1f}",
        resolved=resolved,
        applied=True,
    )


def draw_spectral(
    params: AudioSpectralPoisonParams,
    *,
    seed: int,
    sample_rate: int,
    channel_layout: str,
    duration: float,
) -> SpectralDraw:
    """Draw the spectral stream in its isolated ``seed + 980`` namespace."""
    return draw_spectral_poison(
        params,
        seed=seed,
        sample_rate=sample_rate,
        channel_layout=channel_layout,
        duration=duration,
    )


def draw_gates(
    rng: random.Random,
    *,
    probability_min: float,
    probability_max: float,
    channel_skip_min: float,
    channel_skip_max: float,
) -> tuple[float, float, float, float, dict[str, float | int | str]]:
    """Draw both application gates without consuming their parameter stream."""
    probability = rng.uniform(probability_min, probability_max)
    roll = rng.random()
    skip_threshold = rng.uniform(channel_skip_min, channel_skip_max)
    skip_roll = rng.random()
    return (
        probability,
        roll,
        skip_threshold,
        skip_roll,
        {
            "probability": round(probability, 6),
            "roll": round(roll, 6),
            "channel_skip": round(skip_threshold, 6),
            "channel_skip_roll": round(skip_roll, 6),
        },
    )


def _probability(rng: random.Random, low: float, high: float) -> tuple[float, float]:
    """Draw one donor probability and roll pair at full precision."""
    return rng.uniform(low, high), rng.random()
