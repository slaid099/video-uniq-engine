"""The explicit objective sweep matrix: 68 registry effects.

Every registry name appears exactly once. The three parameter vectors are a
lower boundary, the donor defaults and an upper boundary; they are never a
Cartesian product. Probabilistic branches are forced active so a random skip
cannot masquerade as coverage. External asset effects select files generated
by the sweep fixture, never committed binaries.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from video_uniq_engine.effects import EFFECT_REGISTRY

__all__ = [
    "EFFECT_NAMES",
    "SweepCase",
    "sweep_cases",
]

EFFECT_NAMES: tuple[str, ...] = (
    "segment_speed",
    "brightness",
    "contrast",
    "saturation",
    "gamma",
    "gamma_rgb",
    "hue_shift",
    "hue_saturation",
    "curves",
    "colorbalance_shadows",
    "colorbalance_midtones",
    "lut3d",
    "audio_pitch",
    "audio_rate",
    "audio_volume",
    "audio_bass",
    "audio_midrange",
    "audio_treble",
    "audio_echo",
    "audio_reverb",
    "audio_noise",
    "audio_stereo_swap",
    "audio_phaser",
    "audio_stereo_widen",
    "loudnorm",
    "audio_spectral_poison",
    "audio_time_warp",
    "audio_quiet_bed",
    "audio_modulation",
    "audio_chorus",
    "audio_flanger",
    "audio_compression",
    "audio_eq_tilt",
    "audio_stereo_expand",
    "audio_room_reverb",
    "audio_replace",
    "noise_main",
    "noise_dust",
    "noise_grain",
    "unsharp",
    "dilate",
    "erode",
    "edge_detect",
    "overlay",
    "ghost_composite",
    "pip_composite",
    "pixel_perturb",
    "particles",
    "dct_perturb",
    "rotate",
    "crop",
    "pad",
    "aspect_ratio_fill",
    "crop_zoom",
    "vignette",
    "zoom_breathing",
    "camera_jitter",
    "rotation_wobble",
    "random_zoom_jumps",
    "gate_weave",
    "brightness_flicker",
    "micro_cuts",
    "speed",
    "frame_blend",
    "frame_repeat",
    "frame_ghosting",
    "time_trim",
    "encoding",
)

_FIXTURES: dict[str, str] = {
    "rotate": "rotated_source",
    "crop": "odd_source",
    "aspect_ratio_fill": "vertical_green_source",
    "audio_stereo_widen": "stereo_source",
    "audio_stereo_expand": "stereo_source",
    "micro_cuts": "long_source",
    "time_trim": "long_source",
    "random_zoom_jumps": "long_source",
}

# Fields that are forced away from their donor default to make a branch active.
_ACTIVE: dict[str, dict[str, Any]] = {
    "aspect_ratio_fill": {"target_width": 360, "target_height": 360},
    "audio_replace": {
        "audio_replace_dir": "audio",
        "audio_replace_required": True,
    },
    "ghost_composite": {"ghost_composite_mode": "blurred_clone"},
    "micro_cuts": {"micro_cuts_mode": "jump_cut"},
    "overlay": {"overlay_dir": "overlays", "overlay_require_asset": True},
    "pip_composite": {"pip_dir": "backgrounds", "pip_require_asset": True},
}

_BOUNDS: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "audio_modulation": (
        {
            "audio_modulation_depth_min": 0.1,
            "audio_modulation_depth_max": 0.1,
            "audio_modulation_rate_min": 0.5,
            "audio_modulation_rate_max": 0.5,
            "audio_modulation_echo_decay_min": 0.0,
            "audio_modulation_echo_decay_max": 0.0,
            "audio_modulation_reverb_room_min": 0.0,
            "audio_modulation_reverb_room_max": 0.0,
            "audio_modulation_compression_ratio_min": 2.0,
            "audio_modulation_compression_ratio_max": 2.0,
        },
        {
            "audio_modulation_depth_min": 0.7,
            "audio_modulation_depth_max": 0.7,
            "audio_modulation_rate_min": 8.0,
            "audio_modulation_rate_max": 8.0,
            "audio_modulation_echo_decay_min": 0.6,
            "audio_modulation_echo_decay_max": 0.6,
            "audio_modulation_reverb_room_min": 0.7,
            "audio_modulation_reverb_room_max": 0.7,
            "audio_modulation_compression_ratio_min": 6.0,
            "audio_modulation_compression_ratio_max": 6.0,
        },
    ),
    "audio_time_warp": (
        {"audio_time_warp_strength_min": 0.0, "audio_time_warp_strength_max": 0.0},
        {"audio_time_warp_strength_min": 1.0, "audio_time_warp_strength_max": 1.0},
    ),
    "audio_quiet_bed": (
        {"audio_quiet_bed_level_min": 0.10, "audio_quiet_bed_level_max": 0.10},
        {"audio_quiet_bed_level_min": 0.25, "audio_quiet_bed_level_max": 0.25},
    ),
    "audio_chorus": (
        {
            "audio_chorus_depth_min": 0.1,
            "audio_chorus_depth_max": 0.1,
            "audio_chorus_rate_min": 0.1,
            "audio_chorus_rate_max": 0.1,
            "audio_chorus_delay_ms_min": 5.0,
            "audio_chorus_delay_ms_max": 5.0,
            "audio_chorus_mix_min": 0.1,
            "audio_chorus_mix_max": 0.1,
        },
        {
            "audio_chorus_depth_min": 0.7,
            "audio_chorus_depth_max": 0.7,
            "audio_chorus_rate_min": 5.0,
            "audio_chorus_rate_max": 5.0,
            "audio_chorus_delay_ms_min": 40.0,
            "audio_chorus_delay_ms_max": 40.0,
            "audio_chorus_mix_min": 0.5,
            "audio_chorus_mix_max": 0.5,
        },
    ),
    "audio_flanger": (
        {
            "audio_flanger_depth_min": 0.1,
            "audio_flanger_depth_max": 0.1,
            "audio_flanger_rate_min": 0.1,
            "audio_flanger_rate_max": 0.1,
            "audio_flanger_delay_ms_min": 1.0,
            "audio_flanger_delay_ms_max": 1.0,
            "audio_flanger_feedback_min": 0.0,
            "audio_flanger_feedback_max": 0.0,
            "audio_flanger_mix_min": 0.1,
            "audio_flanger_mix_max": 0.1,
        },
        {
            "audio_flanger_depth_min": 0.7,
            "audio_flanger_depth_max": 0.7,
            "audio_flanger_rate_min": 5.0,
            "audio_flanger_rate_max": 5.0,
            "audio_flanger_delay_ms_min": 10.0,
            "audio_flanger_delay_ms_max": 10.0,
            "audio_flanger_feedback_min": 0.7,
            "audio_flanger_feedback_max": 0.7,
            "audio_flanger_mix_min": 0.5,
            "audio_flanger_mix_max": 0.5,
        },
    ),
    "audio_compression": (
        {
            "audio_compression_threshold_db_min": -30.0,
            "audio_compression_threshold_db_max": -30.0,
            "audio_compression_ratio_min": 1.5,
            "audio_compression_ratio_max": 1.5,
            "audio_compression_attack_ms_min": 5.0,
            "audio_compression_attack_ms_max": 5.0,
            "audio_compression_release_ms_min": 50.0,
            "audio_compression_release_ms_max": 50.0,
            "audio_compression_makeup_db_min": 0.0,
            "audio_compression_makeup_db_max": 0.0,
        },
        {
            "audio_compression_threshold_db_min": -5.0,
            "audio_compression_threshold_db_max": -5.0,
            "audio_compression_ratio_min": 6.0,
            "audio_compression_ratio_max": 6.0,
            "audio_compression_attack_ms_min": 50.0,
            "audio_compression_attack_ms_max": 50.0,
            "audio_compression_release_ms_min": 400.0,
            "audio_compression_release_ms_max": 400.0,
            "audio_compression_makeup_db_min": 6.0,
            "audio_compression_makeup_db_max": 6.0,
        },
    ),
    "audio_eq_tilt": (
        {
            "audio_eq_tilt_tilt_db_min": -6.0,
            "audio_eq_tilt_tilt_db_max": -6.0,
            "audio_eq_tilt_pivot_hz_min": 200.0,
            "audio_eq_tilt_pivot_hz_max": 200.0,
            "audio_eq_tilt_mix_min": 0.1,
            "audio_eq_tilt_mix_max": 0.1,
        },
        {
            "audio_eq_tilt_tilt_db_min": 6.0,
            "audio_eq_tilt_tilt_db_max": 6.0,
            "audio_eq_tilt_pivot_hz_min": 4000.0,
            "audio_eq_tilt_pivot_hz_max": 4000.0,
            "audio_eq_tilt_mix_min": 1.0,
            "audio_eq_tilt_mix_max": 1.0,
        },
    ),
    "audio_stereo_expand": (
        {
            "audio_stereo_expand_width_min": 0.0,
            "audio_stereo_expand_width_max": 0.0,
            "audio_stereo_expand_mix_min": 0.1,
            "audio_stereo_expand_mix_max": 0.1,
        },
        {
            "audio_stereo_expand_width_min": 0.6,
            "audio_stereo_expand_width_max": 0.6,
            "audio_stereo_expand_mix_min": 0.5,
            "audio_stereo_expand_mix_max": 0.5,
        },
    ),
    "audio_room_reverb": (
        {
            "audio_room_reverb_decay_min": 0.1,
            "audio_room_reverb_decay_max": 0.1,
            "audio_room_reverb_pre_delay_ms_min": 5.0,
            "audio_room_reverb_pre_delay_ms_max": 5.0,
            "audio_room_reverb_mix_min": 0.1,
            "audio_room_reverb_mix_max": 0.1,
        },
        {
            "audio_room_reverb_decay_min": 0.6,
            "audio_room_reverb_decay_max": 0.6,
            "audio_room_reverb_pre_delay_ms_min": 60.0,
            "audio_room_reverb_pre_delay_ms_max": 60.0,
            "audio_room_reverb_mix_min": 0.4,
            "audio_room_reverb_mix_max": 0.4,
        },
    ),
    "aspect_ratio_fill": (
        {"target_width": 240, "target_height": 360},
        {"target_width": 480, "target_height": 360},
    ),
    "encoding": (
        {
            # CRF 0 is lossless and cannot satisfy the 2S output size gate.
            "crf_min": 18,
            "crf_max": 18,
            "preset": "ultrafast",
            "audio_bitrate_min": 64,
            "audio_bitrate_max": 64,
            "faststart": False,
        },
        {
            "crf_min": 51,
            "crf_max": 51,
            "preset": "veryslow",
            "audio_bitrate_min": 320,
            "audio_bitrate_max": 320,
            "faststart": True,
        },
    ),
}


@dataclass(frozen=True)
class SweepCase:
    """One effect and one parameter vector of the objective sweep."""

    effect: str
    mode: str
    params: dict[str, Any]
    fixture: str
    active: bool = True


def sweep_cases() -> tuple[SweepCase, ...]:
    """Build the 68 effects times three valid parameter vectors."""
    cases: list[SweepCase] = []
    for name in EFFECT_NAMES:
        fixture = _FIXTURES.get(name, "synthetic_source")
        for mode, params in _vectors(name):
            cases.append(SweepCase(name, mode, params, fixture))
    return tuple(cases)


def _vectors(name: str) -> tuple[tuple[str, dict[str, Any]], ...]:
    """Return the min, baseline and max vectors of one effect."""
    model = EFFECT_REGISTRY[name].params_model
    defaults = model().model_dump(mode="json")
    lower = dict(defaults)
    upper = dict(defaults)
    active = dict(_ACTIVE.get(name, {}))
    fields = model.model_fields
    for field, info in fields.items():
        value = info.default
        if field.endswith("_enabled"):
            active[field] = True
        elif "probability" in field and field.endswith(("_min", "_max")):
            active[field] = 1.0
        elif "skip" in field and field.endswith(("_min", "_max")):
            active[field] = 0.0
        elif field.endswith("_min") and f"{field[:-4]}_max" in fields:
            pair = f"{field[:-4]}_max"
            lower[field] = lower[pair] = value
            upper[field] = upper[pair] = fields[pair].default
    lower.update(active)
    upper.update(active)
    if name in _BOUNDS:
        low, high = _BOUNDS[name]
        lower.update(low)
        upper.update(high)
    return (
        ("min", lower),
        ("baseline", {**active}),
        ("max", upper),
    )
