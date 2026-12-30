"""Approved v0.5.0 profile families.

The video cascade and audio levers were shown to the user and approved on
2026-12-30; the committed evidence is
``calibration/reports/v0.5.0/evidence.json``. The data lives in its own module
so ``profile_family_data.py`` stays inside the 300-line audit limit.
"""

from __future__ import annotations

from typing import Any

from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.profile.models import ProfileFamily

__all__ = ["V050_FAMILIES"]

_EVIDENCE = "calibration/reports/v0.5.0/evidence.json"


def _effect(name: str, **params: Any) -> ProfileEffect:
    return ProfileEffect(name=name, params=params)


def _v050_family(
    family_id: str,
    *effects: ProfileEffect,
    description: str,
) -> ProfileFamily:
    return ProfileFamily(
        id=family_id,
        effects=effects,
        status="approved",
        evidence=_EVIDENCE,
        budget=0.0,
        description=description,
    )


_DCT_PERTURB = _effect(
    "dct_perturb",
    dct_perturb_block_size=4,
    dct_perturb_strength_min=0.2,
    dct_perturb_strength_max=0.2,
    dct_perturb_channel_skip_min=0.0,
    dct_perturb_channel_skip_max=0.0,
)
_PIXEL_PERTURB = _effect(
    "pixel_perturb",
    pixel_perturb_strength_min=6.0,
    pixel_perturb_strength_max=6.0,
    pixel_perturb_probability_min=1.0,
    pixel_perturb_probability_max=1.0,
)
_GHOST_COMPOSITE = _effect(
    "ghost_composite",
    ghost_composite_mode="blurred_clone",
    ghost_composite_skip_min=0.0,
    ghost_composite_skip_max=0.0,
    ghost_composite_opacity_min=0.9,
    ghost_composite_opacity_max=0.9,
    ghost_composite_blur_sigma_min=40.0,
    ghost_composite_blur_sigma_max=40.0,
)
_PARTICLES = _effect(
    "particles",
    particles_enabled=True,
    particles_density_min=100,
    particles_density_max=100,
    particles_opacity_min=0.8,
    particles_opacity_max=0.8,
    particles_size_min=6,
    particles_size_max=6,
    particles_speed_min=0.8,
    particles_speed_max=0.8,
)
_FRAME_BLEND = _effect(
    "frame_blend",
    frame_blend_enabled=True,
    frame_blend_probability_min=1.0,
    frame_blend_probability_max=1.0,
    frame_blend_opacity_min=0.7,
    frame_blend_opacity_max=0.7,
)
_FRAME_GHOSTING = _effect(
    "frame_ghosting",
    frame_ghosting_enabled=True,
    frame_ghosting_channel_skip_min=0.0,
    frame_ghosting_channel_skip_max=0.0,
    frame_ghosting_opacity_min=0.5,
    frame_ghosting_opacity_max=0.5,
)
_GATE_WEAVE = _effect(
    "gate_weave",
    gate_weave_amplitude_min=1.0,
    gate_weave_amplitude_max=1.0,
    gate_weave_probability_min=1.0,
    gate_weave_probability_max=1.0,
)
_CAMERA_JITTER = _effect(
    "camera_jitter",
    camera_jitter_amplitude_min=2.0,
    camera_jitter_amplitude_max=2.0,
    camera_jitter_duration_intensity_min=0.05,
    camera_jitter_duration_intensity_max=0.05,
    camera_jitter_gap_intensity_min=0.1,
    camera_jitter_gap_intensity_max=0.1,
    camera_jitter_freq_min=8.0,
    camera_jitter_freq_max=8.0,
)
_ZOOM_BREATHING = _effect(
    "zoom_breathing",
    zoom_breathing_depth_min=5.0,
    zoom_breathing_depth_max=5.0,
    zoom_breathing_duration_intensity_min=0.1,
    zoom_breathing_duration_intensity_max=0.1,
    zoom_breathing_gap_intensity_min=0.2,
    zoom_breathing_gap_intensity_max=0.2,
    zoom_breathing_center_x_min=-1.0,
    zoom_breathing_center_x_max=1.0,
    zoom_breathing_center_y_min=-1.0,
    zoom_breathing_center_y_max=1.0,
)
_UNSHARP = _effect("unsharp", unsharp_min=1.2, unsharp_max=1.2)
_CURVES = _effect(
    "curves",
    curves_probability_min=1.0,
    curves_probability_max=1.0,
)
_CASCADE_ROTATE = _effect("rotate", rotate_min=-180.0, rotate_max=4.0)
_CASCADE_WOBBLE = _effect(
    "rotation_wobble",
    rotation_wobble_depth_min=0.0,
    rotation_wobble_depth_max=2.0,
    rotation_wobble_duration_intensity_min=1.0,
    rotation_wobble_duration_intensity_max=1.0,
    rotation_wobble_gap_intensity_min=1.0,
    rotation_wobble_gap_intensity_max=1.0,
)
_CASCADE_SELF_BLUR = _effect(
    "pip_composite",
    pip_skip_min=0.0,
    pip_skip_max=0.0,
    pip_scale_min=0.85,
    pip_scale_max=0.85,
    pip_composite_mode="self_blur",
    pip_self_blur_scale_min=0.85,
    pip_self_blur_scale_max=0.85,
    pip_self_blur_zoom_min=1.10,
    pip_self_blur_zoom_max=1.30,
    pip_self_blur_blur_sigma_min=30.0,
    pip_self_blur_blur_sigma_max=50.0,
    pip_require_asset=False,
)
_BRIGHTNESS = _effect("brightness", brightness_min=0.0, brightness_max=1.18)

_AUDIO_MODULATION = _effect(
    "audio_modulation",
    audio_modulation_enabled=True,
    audio_modulation_probability_min=1.0,
    audio_modulation_probability_max=1.0,
    audio_modulation_channel_skip_min=0.0,
    audio_modulation_channel_skip_max=0.0,
    audio_modulation_depth_min=0.1,
    audio_modulation_depth_max=0.2,
    audio_modulation_rate_min=0.5,
    audio_modulation_rate_max=4.0,
    audio_modulation_echo_decay_min=0.0,
    audio_modulation_echo_decay_max=0.1,
    audio_modulation_reverb_room_min=0.0,
    audio_modulation_reverb_room_max=0.15,
    audio_modulation_compression_ratio_min=2.0,
    audio_modulation_compression_ratio_max=2.5,
)
_AUDIO_QUIET_BED = _effect(
    "audio_quiet_bed",
    audio_quiet_bed_enabled=True,
    audio_quiet_bed_probability_min=1.0,
    audio_quiet_bed_probability_max=1.0,
    audio_quiet_bed_level_min=0.10,
    audio_quiet_bed_level_max=0.25,
)

V050_FAMILIES: tuple[ProfileFamily, ...] = (
    _v050_family(
        "family/cascade-all-no-edge",
        _DCT_PERTURB,
        _PIXEL_PERTURB,
        _GHOST_COMPOSITE,
        _PARTICLES,
        _FRAME_BLEND,
        _FRAME_GHOSTING,
        _GATE_WEAVE,
        _CAMERA_JITTER,
        _ZOOM_BREATHING,
        _UNSHARP,
        _CURVES,
        _CASCADE_ROTATE,
        _CASCADE_WOBBLE,
        _CASCADE_SELF_BLUR,
        _BRIGHTNESS,
        description=(
            "Approved cascade without edge_detect; brightness max 1.18, "
            "rotate max 4.0, wobble max 2.0, SELF-BLUR without assets."
        ),
    ),
    _v050_family(
        "family/audio-modulation",
        _AUDIO_MODULATION,
        description=(
            "Weak audio modulation only: depth max 0.2, rate max 4.0 Hz, "
            "echo decay max 0.1, reverb room max 0.15, compression max 2.5."
        ),
    ),
    _v050_family(
        "family/audio-quiet-bed",
        _AUDIO_QUIET_BED,
        description=(
            "Approved quiet bed at the strong 25% mix; level range "
            "[0.10, 0.25] with the approved upper bound 0.25."
        ),
    ),
)
