"""Donor-order random draws for the merged texture stage."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from video_uniq_engine.effects.params import ffmpeg_seed
from video_uniq_engine.schemas.effect.params import (
    NoiseDustParams,
    NoiseGrainParams,
    NoiseMainParams,
    UnsharpParams,
)

__all__ = [
    "PROBABILITY_SKIP",
    "UNSHARP_NOOP",
    "TextureDraw",
    "draw_noise_dust",
    "draw_noise_grain",
    "draw_noise_main",
    "draw_unsharp",
]

PROBABILITY_SKIP = "probability_skip"
UNSHARP_NOOP = "unsharp_no_op"
_UNSHARP_KERNELS = (3, 5, 7, 9)
_UNSHARP_EPSILON = 0.05


@dataclass(frozen=True)
class TextureDraw:
    """One resolved texture draw: optional filter, manifest values and skip."""

    filter: str | None
    resolved: dict[str, Any]
    applied: bool
    reason: str | None = None


def draw_noise_main(params: NoiseMainParams, rng: random.Random, seed: int) -> TextureDraw:
    """Draw the always-on temporal noise layer."""
    strength = rng.randint(params.noise_main_min, params.noise_main_max)
    return _noise_draw(strength, "t", seed)


def draw_noise_dust(params: NoiseDustParams, rng: random.Random, seed: int) -> TextureDraw:
    """Draw the probability-gated uniform temporal dust layer."""
    probability = rng.uniform(params.noise_dust_probability_min, params.noise_dust_probability_max)
    roll = rng.random()
    resolved: dict[str, Any] = {"probability": _round(probability), "roll": _round(roll)}
    if roll >= probability:
        return TextureDraw(None, resolved, False, PROBABILITY_SKIP)
    strength = rng.randint(params.noise_dust_min, params.noise_dust_max)
    return _noise_draw(strength, "t+u", seed, resolved)


def draw_noise_grain(params: NoiseGrainParams, rng: random.Random, seed: int) -> TextureDraw:
    """Draw the probability-gated averaged grain layer."""
    probability = rng.uniform(
        params.noise_grain_probability_min,
        params.noise_grain_probability_max,
    )
    roll = rng.random()
    resolved: dict[str, Any] = {"probability": _round(probability), "roll": _round(roll)}
    if roll >= probability:
        return TextureDraw(None, resolved, False, PROBABILITY_SKIP)
    strength = rng.randint(params.noise_grain_min, params.noise_grain_max)
    return _noise_draw(strength, "a", seed, resolved)


def draw_unsharp(params: UnsharpParams, rng: random.Random) -> TextureDraw:
    """Draw the donor unsharp amount and kernel with its near-zero no-op gate."""
    amount = rng.uniform(params.unsharp_min, params.unsharp_max)
    resolved: dict[str, Any] = {"amount": _round(amount)}
    if abs(amount) <= _UNSHARP_EPSILON:
        return TextureDraw(None, resolved, False, UNSHARP_NOOP)
    kernel = rng.choice(_UNSHARP_KERNELS)
    resolved["kernel"] = kernel
    graph = f"unsharp=luma_msize_x={kernel}:luma_msize_y={kernel}:luma_amount={amount:.6f}"
    return TextureDraw(graph, resolved, True)


def _noise_draw(
    strength: int,
    flags: str,
    seed: int,
    resolved: dict[str, Any] | None = None,
) -> TextureDraw:
    """Build one seeded noise filter and its manifest values."""
    filter_seed = ffmpeg_seed(seed)
    data = dict(resolved or {})
    data.update({"strength": strength, "flags": flags, "seed": filter_seed})
    graph = f"noise=alls={strength}:allf={flags}:all_seed={filter_seed}"
    return TextureDraw(graph, data, True)


def _round(value: float) -> float:
    """Round a manifest value to the graph precision."""
    return round(value, 6)
