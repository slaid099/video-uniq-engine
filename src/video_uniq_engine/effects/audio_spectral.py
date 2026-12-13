"""Seeded inaudible ``audio_spectral_poison`` planning and graph fragment.

The donor generated pink noise with an unseeded ``anoisesrc``. This module keeps
the donor chain (pink noise, highpass at the chosen frequency, volume, then a
non-normalizing ``amix``) but seeds the noise source and refuses a frequency at
or above the Nyquist limit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from video_uniq_engine.effects.params import effect_rng, effect_seed, ffmpeg_seed
from video_uniq_engine.schemas.effect.audio_params import AudioSpectralPoisonParams

__all__ = [
    "SpectralDraw",
    "SpectralPlan",
    "draw_spectral_poison",
    "spectral_graph_fragment",
    "spectral_source_filter",
]


@dataclass(frozen=True)
class SpectralPlan:
    """Resolved parameters of one spectral noise mix."""

    frequency: int
    level: float
    seed: int
    sample_rate: int
    channel_layout: str
    duration: float


@dataclass(frozen=True)
class SpectralDraw:
    """Outcome of the spectral skip/draw stream."""

    plan: SpectralPlan | None = None
    resolved: dict[str, Any] = field(default_factory=dict)
    applied: bool = False
    reason: str | None = None


def draw_spectral_poison(
    params: AudioSpectralPoisonParams,
    *,
    seed: int,
    sample_rate: int,
    channel_layout: str,
    duration: float,
) -> SpectralDraw:
    """Draw the donor skip roll, frequency and level from ``seed + 980``."""
    if not params.audio_spectral_poison_enabled:
        return SpectralDraw(resolved={"enabled": False}, reason="disabled_by_default")
    rng = effect_rng(seed, "audio_spectral_poison")
    skip_threshold = rng.uniform(
        params.audio_spectral_poison_channel_skip_min,
        params.audio_spectral_poison_channel_skip_max,
    )
    skip_roll = rng.random()
    resolved: dict[str, Any] = {
        "skip_threshold": round(skip_threshold, 6),
        "skip_roll": round(skip_roll, 6),
    }
    if skip_roll < skip_threshold:
        return SpectralDraw(resolved=resolved, reason="channel_skip")
    frequency = rng.uniform(
        params.audio_spectral_poison_freq_min,
        params.audio_spectral_poison_freq_max,
    )
    level = rng.uniform(
        params.audio_spectral_poison_noise_level_min,
        params.audio_spectral_poison_noise_level_max,
    )
    resolved.update(frequency=round(frequency), level=round(level, 6))
    if frequency >= sample_rate / 2:
        resolved["nyquist"] = sample_rate / 2
        return SpectralDraw(resolved=resolved, reason="nyquist_exceeded")
    frequency_hz = int(frequency)
    plan = SpectralPlan(
        frequency=frequency_hz,
        level=level,
        seed=ffmpeg_seed(effect_seed(seed, "audio_spectral_poison")),
        sample_rate=sample_rate,
        channel_layout=channel_layout,
        duration=duration,
    )
    resolved["seed"] = plan.seed
    return SpectralDraw(plan=plan, resolved=resolved, applied=True)


def spectral_source_filter(plan: SpectralPlan) -> str:
    """Return the donor pink-noise/highpass/volume chain with an explicit seed."""
    return (
        f"anoisesrc=color=pink:amplitude=0.5:duration={plan.duration:.6f}"
        f":sample_rate={plan.sample_rate}:seed={plan.seed},"
        f"highpass=f={plan.frequency},volume={plan.level:.6f},"
        f"aresample=osr={plan.sample_rate}:ochl={plan.channel_layout}"
    )


def spectral_graph_fragment(base_label: str, out_label: str, plan: SpectralPlan) -> str:
    """Mix the spectral noise into the current audio without renormalizing it."""
    source = spectral_source_filter(plan)
    return (
        f"{source}[asp_src];"
        f"[{base_label}][asp_src]amix=inputs=2:weights='1 1':duration=first:"
        f"dropout_transition=0:normalize=0,alimiter=limit=0.95[{out_label}]"
    )
