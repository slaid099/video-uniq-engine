"""Unit tests for geometry-wave parameter models and seed offsets."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from video_uniq_engine.effects.params import SEED_OFFSETS, effect_rng
from video_uniq_engine.schemas.effect.params import (
    AspectRatioFillParams,
    BrightnessFlickerParams,
    CameraJitterParams,
    CropParams,
    CropZoomParams,
    GateWeaveParams,
    MicroCutsParams,
    PadParams,
    RandomZoomJumpsParams,
    RotateParams,
    RotationWobbleParams,
    VignetteParams,
    ZoomBreathingParams,
    _RangeModel,
)

_INVERTED_RANGES = [
    (RotateParams, {"rotate_min": 5.0, "rotate_max": 4.0}),
    (CropParams, {"crop_min": 50, "crop_max": 10}),
    (PadParams, {"pad_min": 25, "pad_max": 5}),
    (AspectRatioFillParams, {"background_blur_sigma_min": 35, "background_blur_sigma_max": 15}),
    (
        AspectRatioFillParams,
        {"background_scale_factor_min": 1.5, "background_scale_factor_max": 1.1},
    ),
    (CropZoomParams, {"crop_zoom_min": 18.0, "crop_zoom_max": 8.0}),
    (VignetteParams, {"vignette_probability_min": 0.7, "vignette_probability_max": 0.3}),
    (VignetteParams, {"vignette_strength_min": 0.7, "vignette_strength_max": 0.3}),
    (ZoomBreathingParams, {"zoom_breathing_depth_min": 2.0, "zoom_breathing_depth_max": 0.5}),
    (
        ZoomBreathingParams,
        {"zoom_breathing_center_x_min": 0.1, "zoom_breathing_center_x_max": -0.1},
    ),
    (CameraJitterParams, {"camera_jitter_amplitude_min": 4.0, "camera_jitter_amplitude_max": 1.0}),
    (CameraJitterParams, {"camera_jitter_freq_min": 20.0, "camera_jitter_freq_max": 8.0}),
    (RotationWobbleParams, {"rotation_wobble_depth_min": 0.7, "rotation_wobble_depth_max": 0.3}),
    (
        RandomZoomJumpsParams,
        {"random_zoom_jumps_count_min": 2, "random_zoom_jumps_count_max": 1},
    ),
    (GateWeaveParams, {"gate_weave_amplitude_min": 2.5, "gate_weave_amplitude_max": 1.5}),
    (
        BrightnessFlickerParams,
        {"brightness_flicker_amplitude_min": 0.025, "brightness_flicker_amplitude_max": 0.01},
    ),
    (MicroCutsParams, {"micro_cuts_count_min": 3, "micro_cuts_count_max": 1}),
    (MicroCutsParams, {"micro_cuts_duration_min": 0.15, "micro_cuts_duration_max": 0.05}),
]


@pytest.mark.parametrize(("model", "overrides"), _INVERTED_RANGES)
def test_inverted_ranges_are_rejected(model: type[_RangeModel], overrides: dict) -> None:
    """A min greater than its max is a validation error, not a silent swap."""
    with pytest.raises(ValidationError, match="min must not exceed max"):
        model.model_validate(overrides)


def test_donor_defaults_are_preserved() -> None:
    """The default ranges match the donor configuration."""
    rotate = RotateParams()
    crop = CropParams()
    pad = PadParams()
    aspect = AspectRatioFillParams()
    crop_zoom = CropZoomParams()
    vignette = VignetteParams()
    breathing = ZoomBreathingParams()
    jitter = CameraJitterParams()
    wobble = RotationWobbleParams()
    jumps = RandomZoomJumpsParams()
    weave = GateWeaveParams()
    flicker = BrightnessFlickerParams()
    cuts = MicroCutsParams()

    assert (rotate.rotate_min, rotate.rotate_max) == (-5.0, 5.0)
    assert (crop.crop_min, crop.crop_max) == (10, 50)
    assert (pad.pad_min, pad.pad_max) == (5, 25)
    assert (aspect.target_width, aspect.target_height) == (0, 0)
    assert (aspect.background_blur_sigma_min, aspect.background_blur_sigma_max) == (15, 35)
    assert (aspect.background_scale_factor_min, aspect.background_scale_factor_max) == (1.1, 1.5)
    assert (crop_zoom.crop_zoom_min, crop_zoom.crop_zoom_max) == (8.0, 18.0)
    assert (vignette.vignette_probability_min, vignette.vignette_probability_max) == (0.3, 0.7)
    assert (breathing.zoom_breathing_depth_min, breathing.zoom_breathing_depth_max) == (0.5, 2.0)
    assert (jitter.camera_jitter_amplitude_min, jitter.camera_jitter_amplitude_max) == (1.0, 4.0)
    assert (jitter.camera_jitter_freq_min, jitter.camera_jitter_freq_max) == (8.0, 20.0)
    assert (wobble.rotation_wobble_depth_min, wobble.rotation_wobble_depth_max) == (0.3, 0.7)
    assert (jumps.random_zoom_jumps_count_min, jumps.random_zoom_jumps_count_max) == (1, 2)
    assert (jumps.random_zoom_jumps_factor_min, jumps.random_zoom_jumps_factor_max) == (
        1.05,
        1.1,
    )
    assert (jumps.random_zoom_jumps_duration_min, jumps.random_zoom_jumps_duration_max) == (
        0.2,
        0.5,
    )
    assert (weave.gate_weave_amplitude_min, weave.gate_weave_amplitude_max) == (1.5, 2.5)
    assert (weave.gate_weave_probability_min, weave.gate_weave_probability_max) == (0.3, 0.5)
    assert (flicker.brightness_flicker_amplitude_min, flicker.brightness_flicker_amplitude_max) == (
        0.01,
        0.025,
    )
    assert (cuts.micro_cuts_count_min, cuts.micro_cuts_count_max) == (1, 3)
    assert (cuts.micro_cuts_duration_min, cuts.micro_cuts_duration_max) == (0.05, 0.15)
    assert cuts.micro_cuts_mode == "jump_cut"


def test_aspect_targets_must_be_set_together() -> None:
    """A resize needs both target dimensions; zero means no resize."""
    assert AspectRatioFillParams().target_width == 0
    with pytest.raises(ValidationError, match="set together"):
        AspectRatioFillParams(target_width=1920)
    with pytest.raises(ValidationError, match="set together"):
        AspectRatioFillParams(target_height=1080)
    assert AspectRatioFillParams(target_width=1920, target_height=1080).target_height == 1080


def test_micro_cuts_mode_is_closed() -> None:
    """Only the donor jump-cut and black-flash modes are accepted."""
    assert MicroCutsParams(micro_cuts_mode="black_flash").micro_cuts_mode == "black_flash"
    with pytest.raises(ValidationError):
        MicroCutsParams.model_validate({"micro_cuts_mode": "freeze"})


class _NaNRange(_RangeModel):
    """Test-only range model with a non-finite bound."""

    def _ranges(self) -> tuple[tuple[float, float], ...]:
        return ((math.nan, 1.0),)


def test_non_finite_ranges_are_rejected() -> None:
    """The shared range validator rejects NaN and infinity explicitly."""
    with pytest.raises(ValidationError, match="finite"):
        _NaNRange()


def test_seed_offsets_match_the_donor() -> None:
    """Every effect keeps its exact donor seed offset."""
    assert SEED_OFFSETS == {
        "color": 0,
        "speed": 200,
        "frame_blend": 200,
        "frame_repeat": 200,
        "frame_ghosting": 205,
        "lut3d": 960,
        "rotate": 100,
        "crop": 100,
        "pad": 100,
        "aspect_ratio_fill": 100,
        "crop_zoom": 850,
        "vignette": 870,
        "zoom_breathing": 800,
        "camera_jitter": 801,
        "rotation_wobble": 802,
        "random_zoom_jumps": 1110,
        "gate_weave": 1120,
        "brightness_flicker": 1130,
        "micro_cuts": 1150,
        "texture": 300,
        "frequency": 400,
        "overlay": 500,
        "particles": 600,
        "pixel_perturb": 880,
        "dct_perturb": 900,
        "ghost_composite": 1100,
        "pip_composite": 1200,
        "time_trim": 1300,
        "audio": 250,
        "audio_spectral_poison": 980,
        "audio_replace": 1200,
        "audio_time_warp": 1510,
        "audio_quiet_bed": 1520,
        "audio_modulation": 1530,
        "audio_chorus": 1540,
        "audio_flanger": 1550,
        "audio_compression": 1560,
        "audio_eq_tilt": 1570,
        "audio_stereo_expand": 1580,
        "audio_room_reverb": 1590,
        "encoding": 1400,
    }


def test_effect_rng_is_deterministic_per_effect() -> None:
    """The same seed and effect replay the same draws; another effect differs."""
    first = effect_rng(42, "rotate")
    second = effect_rng(42, "rotate")
    other = effect_rng(42, "crop_zoom")

    assert [first.random() for _ in range(4)] == [second.random() for _ in range(4)]
    assert effect_rng(42, "rotate").random() != other.random()
