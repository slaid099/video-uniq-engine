"""Donor-compatible seed offsets and effect-local RNGs."""

from __future__ import annotations

import random

__all__ = ["SEED_OFFSETS", "effect_rng"]

SEED_OFFSETS: dict[str, int] = {
    "color": 0,
    "rotate": 100,
    "crop": 100,
    "pad": 100,
    "aspect_ratio_fill": 100,
    "crop_zoom": 850,
    "vignette": 870,
    "zoom_breathing": 800,
    "camera_jitter": 801,
    "rotation_wobble": 802,
    "lut3d": 960,
    "random_zoom_jumps": 1110,
    "gate_weave": 1120,
    "brightness_flicker": 1130,
    "micro_cuts": 1150,
}


def effect_rng(seed: int, effect: str) -> random.Random:
    """Return the donor-compatible effect-local RNG for one job seed."""
    return random.Random(seed + SEED_OFFSETS[effect])
