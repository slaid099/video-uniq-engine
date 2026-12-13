"""Unit tests for the typed color-wave parameters and their donor defaults."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from video_uniq_engine.schemas.effect.color_params import (
    BrightnessParams,
    ColorbalanceMidtonesParams,
    ColorbalanceShadowsParams,
    ContrastParams,
    CurvesParams,
    GammaParams,
    GammaRgbParams,
    HueSaturationParams,
    HueShiftParams,
    Lut3dParams,
    SaturationParams,
)
from video_uniq_engine.schemas.effect.params import BrightnessParams as Reexported

_DEFAULTS = [
    (BrightnessParams, "brightness", 0.82, 1.18),
    (ContrastParams, "contrast", 0.82, 1.18),
    (SaturationParams, "saturation", 0.65, 1.35),
    (GammaParams, "gamma", 0.80, 1.20),
    (GammaRgbParams, "gamma_rgb", 0.85, 1.15),
    (HueShiftParams, "hue_shift", -15.0, 15.0),
    (HueSaturationParams, "hue_saturation", 0.8, 1.2),
    (CurvesParams, "curves_probability", 0.2, 0.4),
    (ColorbalanceShadowsParams, "colorbalance_shadows", -0.15, 0.15),
    (ColorbalanceMidtonesParams, "colorbalance_midtones", -0.15, 0.15),
    (Lut3dParams, "lut3d_opacity", 0.15, 0.35),
]


def test_color_params_are_reexported_by_the_shared_module() -> None:
    """The geometry module re-exports the same typed classes."""
    assert Reexported is BrightnessParams


@pytest.mark.parametrize(("model", "prefix", "low", "high"), _DEFAULTS)
def test_defaults_match_the_donor_working_range(
    model: type,
    prefix: str,
    low: float,
    high: float,
) -> None:
    """Every model starts at the donor baseline, not at a technical limit."""
    params = model()
    assert getattr(params, f"{prefix}_min") == low
    assert getattr(params, f"{prefix}_max") == high


def test_lut3d_defaults_match_the_donor_channel_skip_and_file() -> None:
    """LUT opacity is 0.15..0.35, channel skip 0.3..0.5 and the file is optional."""
    params = Lut3dParams()

    assert (params.lut3d_opacity_min, params.lut3d_opacity_max) == (0.15, 0.35)
    assert (params.lut3d_channel_skip_min, params.lut3d_channel_skip_max) == (0.3, 0.5)
    assert params.lut3d_file is None


@pytest.mark.parametrize(
    ("model", "overrides"),
    [
        (BrightnessParams, {"brightness_min": -0.01}),
        (BrightnessParams, {"brightness_max": 2.01}),
        (ContrastParams, {"contrast_min": -0.01}),
        (ContrastParams, {"contrast_max": 3.01}),
        (SaturationParams, {"saturation_min": -0.01}),
        (SaturationParams, {"saturation_max": 3.01}),
        (GammaParams, {"gamma_min": 0.09}),
        (GammaParams, {"gamma_max": 3.01}),
        (GammaRgbParams, {"gamma_rgb_min": 0.09}),
        (GammaRgbParams, {"gamma_rgb_max": 3.01}),
        (HueShiftParams, {"hue_shift_min": -181.0}),
        (HueShiftParams, {"hue_shift_max": 181.0}),
        (HueSaturationParams, {"hue_saturation_min": -0.01}),
        (HueSaturationParams, {"hue_saturation_max": 3.01}),
        (CurvesParams, {"curves_probability_min": -0.01}),
        (CurvesParams, {"curves_probability_max": 1.01}),
        (ColorbalanceShadowsParams, {"colorbalance_shadows_min": -1.01}),
        (ColorbalanceShadowsParams, {"colorbalance_shadows_max": 1.01}),
        (ColorbalanceMidtonesParams, {"colorbalance_midtones_min": -1.01}),
        (ColorbalanceMidtonesParams, {"colorbalance_midtones_max": 1.01}),
        (Lut3dParams, {"lut3d_opacity_min": -0.01}),
        (Lut3dParams, {"lut3d_opacity_max": 1.01}),
        (Lut3dParams, {"lut3d_channel_skip_min": -0.01}),
        (Lut3dParams, {"lut3d_channel_skip_max": 1.01}),
    ],
)
def test_technical_limits_reject_values_ffmpeg_cannot_honor(
    model: type,
    overrides: dict[str, float],
) -> None:
    """Typed validation keeps a widened range inside FFmpeg's hard bounds."""
    with pytest.raises(ValidationError):
        model(**overrides)


@pytest.mark.parametrize(
    ("model", "overrides"),
    [
        (BrightnessParams, {"brightness_min": 1.2, "brightness_max": 1.1}),
        (ContrastParams, {"contrast_min": 1.2, "contrast_max": 1.1}),
        (SaturationParams, {"saturation_min": 1.2, "saturation_max": 1.1}),
        (GammaParams, {"gamma_min": 1.2, "gamma_max": 1.1}),
        (GammaRgbParams, {"gamma_rgb_min": 1.2, "gamma_rgb_max": 1.1}),
        (HueShiftParams, {"hue_shift_min": 15.0, "hue_shift_max": -15.0}),
        (HueSaturationParams, {"hue_saturation_min": 1.2, "hue_saturation_max": 1.1}),
        (CurvesParams, {"curves_probability_min": 0.4, "curves_probability_max": 0.2}),
        (
            ColorbalanceShadowsParams,
            {"colorbalance_shadows_min": 0.15, "colorbalance_shadows_max": -0.15},
        ),
        (
            ColorbalanceMidtonesParams,
            {"colorbalance_midtones_min": 0.15, "colorbalance_midtones_max": -0.15},
        ),
        (Lut3dParams, {"lut3d_opacity_min": 0.35, "lut3d_opacity_max": 0.15}),
        (Lut3dParams, {"lut3d_channel_skip_min": 0.5, "lut3d_channel_skip_max": 0.3}),
    ],
)
def test_inverted_ranges_are_rejected(model: type, overrides: dict[str, float]) -> None:
    """A typo cannot turn a random range into an empty or reversed interval."""
    with pytest.raises(ValidationError, match="min must not exceed max"):
        model(**overrides)


def test_neutral_values_are_valid_for_every_eq_parameter() -> None:
    """The donor-neutral values 1.0, 0 degrees and zero balance stay valid."""
    assert BrightnessParams(brightness_min=1.0, brightness_max=1.0).brightness_min == 1.0
    assert ContrastParams(contrast_min=1.0, contrast_max=1.0).contrast_min == 1.0
    assert SaturationParams(saturation_min=1.0, saturation_max=1.0).saturation_min == 1.0
    assert GammaParams(gamma_min=1.0, gamma_max=1.0).gamma_min == 1.0
    assert GammaRgbParams(gamma_rgb_min=1.0, gamma_rgb_max=1.0).gamma_rgb_min == 1.0
    assert HueShiftParams(hue_shift_min=0.0, hue_shift_max=0.0).hue_shift_min == 0.0
    assert (
        HueSaturationParams(hue_saturation_min=1.0, hue_saturation_max=1.0).hue_saturation_min
        == 1.0
    )
    assert (
        CurvesParams(curves_probability_min=1.0, curves_probability_max=1.0).curves_probability_min
        == 1.0
    )
    assert (
        ColorbalanceShadowsParams(
            colorbalance_shadows_min=0.0,
            colorbalance_shadows_max=0.0,
        ).colorbalance_shadows_min
        == 0.0
    )
    assert (
        ColorbalanceMidtonesParams(
            colorbalance_midtones_min=0.0,
            colorbalance_midtones_max=0.0,
        ).colorbalance_midtones_min
        == 0.0
    )
    assert Lut3dParams(lut3d_opacity_min=1.0, lut3d_opacity_max=1.0).lut3d_opacity_min == 1.0


def test_only_finite_values_are_accepted() -> None:
    """NaN and infinity are rejected even when a custom subclass widens fields."""
    with pytest.raises(ValidationError):
        BrightnessParams(brightness_min=math.nan, brightness_max=1.0)
    with pytest.raises(ValidationError):
        BrightnessParams(brightness_min=0.9, brightness_max=math.inf)


@pytest.mark.parametrize(
    "value",
    ["cool.cube", "nested/cool.cube", "Cinematic.CUBE"],
)
def test_lut3d_file_accepts_pool_relative_names(value: str) -> None:
    """A profile LUT is a safe name inside the engine-owned pool."""
    assert Lut3dParams(lut3d_file=value).lut3d_file == value


@pytest.mark.parametrize(
    "value",
    ["", "   ", "../secret.cube", "/etc/passwd", "nested/../../secret.cube"],
)
def test_lut3d_file_rejects_empty_and_escaping_paths(value: str) -> None:
    """Traversal, absolute paths and blank names fail typed validation."""
    with pytest.raises(ValidationError):
        Lut3dParams(lut3d_file=value)


def test_lut3d_dump_is_json_safe() -> None:
    """Manifest serialization keeps the relative file name as a string."""
    payload = Lut3dParams(lut3d_file="cool.cube").model_dump(mode="json")

    assert payload["lut3d_file"] == "cool.cube"
    assert payload["lut3d_channel_skip_min"] == 0.3
