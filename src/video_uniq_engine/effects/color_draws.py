"""Donor-order random draws for the merged color stage."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel

from video_uniq_engine.effects.lut3d import (
    cube_filter,
    discover_lut_pool,
    lut_display_name,
    parse_cube,
    resolve_lut_file,
)
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import EffectContext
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

COLORBALANCE_JITTER = 0.03
_CURVES_PRESETS = ("darker", "lighter", "increase_contrast")
_CURVES_MODES = ("exp", "linear")
_CURVES_SKIP_REASON = "curves_probability_skip"
_LUT_SKIP_REASON = "lut3d_skipped"
_LUT_MISSING_REASON = "lut_missing"
_LUT_POOL_EMPTY_REASON = "lut_pool_empty"


@dataclass(frozen=True)
class _LutPlan:
    """Resolved LUT decision for one color stage."""

    applied: bool
    reason: str | None
    filter: str | None
    opacity: float | None
    resolved: dict[str, Any]


def _draw_eq(
    effects: Mapping[str, BaseModel],
    rng: random.Random,
) -> tuple[str | None, dict[str, dict[str, Any]]]:
    """Draw the five eq-compatible parameters in donor order."""
    parts: list[str] = []
    resolved: dict[str, dict[str, Any]] = {}
    if "brightness" in effects:
        brightness = cast(BrightnessParams, effects["brightness"])
        value = rng.uniform(brightness.brightness_min, brightness.brightness_max)
        parts.append(f"brightness={_fmt(value - 1.0)}")
        resolved["brightness"] = {"brightness": _round(value)}
    if "contrast" in effects:
        contrast = cast(ContrastParams, effects["contrast"])
        value = rng.uniform(contrast.contrast_min, contrast.contrast_max)
        parts.append(f"contrast={_fmt(value)}")
        resolved["contrast"] = {"contrast": _round(value)}
    if "saturation" in effects:
        saturation = cast(SaturationParams, effects["saturation"])
        value = rng.uniform(saturation.saturation_min, saturation.saturation_max)
        parts.append(f"saturation={_fmt(value)}")
        resolved["saturation"] = {"saturation": _round(value)}
    if "gamma" in effects:
        gamma = cast(GammaParams, effects["gamma"])
        value = rng.uniform(gamma.gamma_min, gamma.gamma_max)
        parts.append(f"gamma={_fmt(value)}")
        resolved["gamma"] = {"gamma": _round(value)}
    if "gamma_rgb" in effects:
        gamma_rgb = cast(GammaRgbParams, effects["gamma_rgb"])
        red = rng.uniform(gamma_rgb.gamma_rgb_min, gamma_rgb.gamma_rgb_max)
        green = rng.uniform(gamma_rgb.gamma_rgb_min, gamma_rgb.gamma_rgb_max)
        blue = rng.uniform(gamma_rgb.gamma_rgb_min, gamma_rgb.gamma_rgb_max)
        parts.append(f"gamma_r={_fmt(red)}:gamma_g={_fmt(green)}:gamma_b={_fmt(blue)}")
        resolved["gamma_rgb"] = {
            "gamma_r": _round(red),
            "gamma_g": _round(green),
            "gamma_b": _round(blue),
        }
    return (f"eq={':'.join(parts)}" if parts else None), resolved


def _draw_hue(
    effects: Mapping[str, BaseModel],
    rng: random.Random,
) -> tuple[str | None, dict[str, dict[str, Any]]]:
    """Draw hue shift and hue saturation as one ``hue`` filter."""
    parts: list[str] = []
    resolved: dict[str, dict[str, Any]] = {}
    if "hue_shift" in effects:
        shift = cast(HueShiftParams, effects["hue_shift"])
        value = rng.uniform(shift.hue_shift_min, shift.hue_shift_max)
        parts.append(f"h={_fmt(value)}")
        resolved["hue_shift"] = {"hue_shift": _round(value)}
    if "hue_saturation" in effects:
        saturation = cast(HueSaturationParams, effects["hue_saturation"])
        value = rng.uniform(saturation.hue_saturation_min, saturation.hue_saturation_max)
        parts.append(f"s={_fmt(value)}")
        resolved["hue_saturation"] = {"hue_saturation": _round(value)}
    return (f"hue={':'.join(parts)}" if parts else None), resolved


def _draw_curves(
    effects: Mapping[str, BaseModel],
    rng: random.Random,
) -> tuple[str | None, dict[str, dict[str, Any]], bool, str | None]:
    """Draw the donor probability and preset/custom curves branch."""
    if "curves" not in effects:
        return None, {}, True, None
    params = cast(CurvesParams, effects["curves"])
    probability = rng.uniform(params.curves_probability_min, params.curves_probability_max)
    roll = rng.random()
    resolved: dict[str, Any] = {"probability": _round(probability), "roll": _round(roll)}
    if roll >= probability:
        return None, {"curves": resolved}, False, _CURVES_SKIP_REASON
    if rng.random() < 0.5:
        preset = rng.choice(_CURVES_PRESETS)
        resolved.update({"branch": "preset", "preset": preset})
        return f"curves=preset={preset}", {"curves": resolved}, True, None
    mode = rng.choice(_CURVES_MODES)
    value = rng.uniform(0.4, 0.7) if mode == "exp" else rng.uniform(0.7, 1.0)
    master = f"0/0 {value:.2f}/1 1/1" if mode == "exp" else f"0/0 1/{value:.2f}"
    resolved.update({"branch": "custom", "mode": mode, "master": master})
    return f"curves=master='{master}'", {"curves": resolved}, True, None


def _draw_colorbalance(
    effects: Mapping[str, BaseModel],
    rng: random.Random,
) -> tuple[str | None, dict[str, dict[str, Any]]]:
    """Draw shadows first, then midtones, clamping to each effect range."""
    parts: list[str] = []
    resolved: dict[str, dict[str, Any]] = {}
    if "colorbalance_shadows" in effects:
        shadows = cast(ColorbalanceShadowsParams, effects["colorbalance_shadows"])
        red, green, blue = _coupled(
            rng,
            shadows.colorbalance_shadows_min,
            shadows.colorbalance_shadows_max,
        )
        parts.extend((f"rs={_fmt(red)}", f"gs={_fmt(green)}", f"bs={_fmt(blue)}"))
        resolved["colorbalance_shadows"] = {
            "rs": _round(red),
            "gs": _round(green),
            "bs": _round(blue),
        }
    if "colorbalance_midtones" in effects:
        midtones = cast(ColorbalanceMidtonesParams, effects["colorbalance_midtones"])
        red, green, blue = _coupled(
            rng,
            midtones.colorbalance_midtones_min,
            midtones.colorbalance_midtones_max,
        )
        parts.extend((f"rm={_fmt(red)}", f"gm={_fmt(green)}", f"bm={_fmt(blue)}"))
        resolved["colorbalance_midtones"] = {
            "rm": _round(red),
            "gm": _round(green),
            "bm": _round(blue),
        }
    return (f"colorbalance={':'.join(parts)}" if parts else None), resolved


def _coupled(rng: random.Random, low: float, high: float) -> tuple[float, float, float]:
    """Draw one base and three jittered channels, clamped to the effect range."""
    base = rng.uniform(low, high)
    red = max(low, min(high, base + rng.uniform(-COLORBALANCE_JITTER, COLORBALANCE_JITTER)))
    green = max(low, min(high, base + rng.uniform(-COLORBALANCE_JITTER, COLORBALANCE_JITTER)))
    blue = max(low, min(high, base + rng.uniform(-COLORBALANCE_JITTER, COLORBALANCE_JITTER)))
    return red, green, blue


def _draw_lut3d(context: EffectContext, effects: Mapping[str, BaseModel]) -> _LutPlan:
    """Select, validate and parameterize the LUT in the donor RNG order."""
    if "lut3d" not in effects:
        return _LutPlan(False, None, None, None, {})
    params = cast(Lut3dParams, effects["lut3d"])
    rng = effect_rng(context.seed, "lut3d")
    threshold = rng.uniform(params.lut3d_channel_skip_min, params.lut3d_channel_skip_max)
    roll = rng.random()
    resolved: dict[str, Any] = {
        "skip_threshold": _round(threshold),
        "skip_roll": _round(roll),
    }
    if roll < threshold:
        return _LutPlan(False, _LUT_SKIP_REASON, None, None, resolved)
    path, reason = _select_lut(params, rng)
    if path is None:
        return _LutPlan(False, reason, None, None, resolved)
    parse_cube(path)
    opacity = rng.uniform(params.lut3d_opacity_min, params.lut3d_opacity_max)
    resolved.update({"lut3d_file": lut_display_name(path), "opacity": _round(opacity)})
    return _LutPlan(True, None, cube_filter(path), opacity, resolved)


def _select_lut(params: Lut3dParams, rng: random.Random) -> tuple[Path | None, str | None]:
    """Resolve an explicit LUT or pick deterministically from the sorted pool."""
    if params.lut3d_file is not None:
        path = resolve_lut_file(params.lut3d_file)
        return (path, None) if path is not None else (None, _LUT_MISSING_REASON)
    pool = discover_lut_pool()
    if not pool:
        return None, _LUT_POOL_EMPTY_REASON
    return rng.choice(pool), None


def _fmt(value: float) -> str:
    """Format one graph parameter with a stable six-decimal precision."""
    return f"{value:.6f}"


def _round(value: float) -> float:
    """Round a manifest value to the graph precision."""
    return round(value, 6)
