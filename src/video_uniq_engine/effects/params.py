"""Donor-compatible seed offsets, effect-local RNGs and FFmpeg seed bounds."""

from __future__ import annotations

import random

__all__ = [
    "FFMPEG_SEED_MODULUS",
    "SEED_OFFSETS",
    "effect_rng",
    "effect_seed",
    "ffmpeg_seed",
]

FFMPEG_SEED_MODULUS = 2**31 - 1

SEED_OFFSETS: dict[str, int] = {
    "color": 0,
    "speed": 200,
    "frame_blend": 200,
    "frame_repeat": 200,
    "frame_ghosting": 205,
    "audio": 250,
    "audio_spectral_poison": 980,
    "audio_replace": 1200,
    "rotate": 100,
    "crop": 100,
    "pad": 100,
    "aspect_ratio_fill": 100,
    "texture": 300,
    "frequency": 400,
    "overlay": 500,
    "particles": 600,
    "zoom_breathing": 800,
    "camera_jitter": 801,
    "rotation_wobble": 802,
    "crop_zoom": 850,
    "vignette": 870,
    "pixel_perturb": 880,
    "dct_perturb": 900,
    "lut3d": 960,
    "ghost_composite": 1100,
    "random_zoom_jumps": 1110,
    "gate_weave": 1120,
    "brightness_flicker": 1130,
    "micro_cuts": 1150,
    "pip_composite": 1200,
    "time_trim": 1300,
    "encoding": 1400,
    "audio_time_warp": 1510,
    "audio_quiet_bed": 1520,
    "audio_modulation": 1530,
    "audio_chorus": 1540,
    "audio_flanger": 1550,
    "audio_compression": 1560,
    "audio_eq_tilt": 1570,
    "audio_stereo_expand": 1580,
    "audio_room_reverb": 1590,
}


def effect_rng(seed: int, effect: str) -> random.Random:
    """Return the donor-compatible effect-local RNG for one job seed."""
    return random.Random(effect_seed(seed, effect))


def effect_seed(seed: int, effect: str) -> int:
    """Return the donor seed namespace value for one effect."""
    return seed + SEED_OFFSETS[effect]


def ffmpeg_seed(seed: int) -> int:
    """Map an engine seed into the signed 32-bit range FFmpeg options accept.

    Engine seeds are 64-bit hashes; ``noise`` and the ``geq`` expression need a
    positive ``int64`` seed FFmpeg parses as an ``int``. The modulo keeps the
    mapping deterministic and preserves the donor offset already applied.
    """
    return seed % FFMPEG_SEED_MODULUS
