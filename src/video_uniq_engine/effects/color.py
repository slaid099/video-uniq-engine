"""Color effects: one merged stage with donor RNG order and a 3D LUT tail.

The five eq-compatible parameters become one ``eq`` filter, hue becomes one
``hue`` filter, and ``curves``/``colorbalance`` keep their donor order. All
color draws share the donor ``seed + 0`` namespace; ``lut3d`` uses its own
``seed + 960`` namespace. The draw functions live in ``color_draws`` so this
module stays the composition and manifest layer.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from video_uniq_engine.effects.color_draws import (
    COLORBALANCE_JITTER,
    _draw_colorbalance,
    _draw_curves,
    _draw_eq,
    _draw_hue,
    _draw_lut3d,
    _LutPlan,
)
from video_uniq_engine.effects.lut3d import canonical_scale_filter
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import EffectContext, source_geometry
from video_uniq_engine.exceptions import EngineError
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
from video_uniq_engine.schemas.effect.models import EffectDefinition, EffectPlan
from video_uniq_engine.schemas.qc.models import OutputColor, QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect
from video_uniq_engine.utils.ffmpeg import CANONICAL_PIX_FMT

__all__ = [
    "COLORBALANCE_JITTER",
    "COLOR_EFFECT_DEFINITIONS",
    "COLOR_EFFECT_MODELS",
    "COLOR_EFFECT_NAMES",
    "COLOR_GROUP",
    "plan_color_effect",
    "plan_color_group",
]

COLOR_GROUP = "color"

COLOR_EFFECT_MODELS: dict[str, type[BaseModel]] = {
    "brightness": BrightnessParams,
    "contrast": ContrastParams,
    "saturation": SaturationParams,
    "gamma": GammaParams,
    "gamma_rgb": GammaRgbParams,
    "hue_shift": HueShiftParams,
    "hue_saturation": HueSaturationParams,
    "curves": CurvesParams,
    "colorbalance_shadows": ColorbalanceShadowsParams,
    "colorbalance_midtones": ColorbalanceMidtonesParams,
    "lut3d": Lut3dParams,
}
COLOR_EFFECT_NAMES = tuple(COLOR_EFFECT_MODELS)


def plan_color_effect(context: EffectContext, params: BaseModel) -> EffectPlan:
    """Plan one color effect through the shared color stage."""
    name = next(
        (name for name, model in COLOR_EFFECT_MODELS.items() if isinstance(params, model)),
        None,
    )
    if name is None:
        raise EngineError("invalid_effect", f"unknown color parameters: {type(params).__name__}")
    return plan_color_group(context, ((name, params),))


COLOR_EFFECT_DEFINITIONS = {
    name: EffectDefinition(
        params_model=model,
        planner=plan_color_effect,
        group=COLOR_GROUP,
    )
    for name, model in COLOR_EFFECT_MODELS.items()
}


def plan_color_group(
    context: EffectContext,
    entries: Sequence[tuple[str, BaseModel]],
) -> EffectPlan:
    """Plan a color recipe in donor order as one filter stage."""
    if not entries:
        raise EngineError("invalid_job", "color group requires at least one effect")
    by_name = dict(entries)
    _reject_unknown(by_name, len(entries))
    rng = effect_rng(context.seed, "color")
    eq_filter, eq_resolved = _draw_eq(by_name, rng)
    hue_filter, hue_resolved = _draw_hue(by_name, rng)
    curves, curves_resolved, curves_applied, curves_reason = _draw_curves(by_name, rng)
    balance_filter, balance_resolved = _draw_colorbalance(by_name, rng)
    lut = _draw_lut3d(context, by_name)
    resolved = {**eq_resolved, **hue_resolved, **curves_resolved, **balance_resolved}
    if lut.resolved:
        resolved["lut3d"] = lut.resolved
    applied = tuple(
        _entry(name, params, curves_applied, curves_reason, lut, resolved)
        for name, params in entries
    )
    graph = _compose_graph(context, (eq_filter, hue_filter, curves, balance_filter), lut)
    geometry = source_geometry(context)
    qc_profile = QcProfile(
        expected_geometry=geometry,
        output_color=OutputColor(),
        color_adjusted=any(entry.applied for entry in applied),
    )
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=context.input_duration,
        geometry=geometry,
        qc_profile=qc_profile,
        applied_effects=applied,
    )


def _reject_unknown(effects: Mapping[str, BaseModel], count: int) -> None:
    """Reject unknown names and duplicates before any RNG draw."""
    if len(effects) != count:
        raise EngineError("invalid_job", "color group contains duplicate effects")
    unknown = sorted(name for name in effects if name not in COLOR_EFFECT_MODELS)
    if unknown:
        raise EngineError("unknown_effect", f"unknown color effect: {unknown[0]}")


def _compose_graph(
    context: EffectContext,
    filters: Sequence[str | None],
    lut: _LutPlan,
) -> str | None:
    """Join the canonicalization prefix, color filters and LUT subgraph.

    A color stage never changes geometry or duration, but a full-range or
    10-bit source must still reach the color math and the LUT as canonical
    BT.709/tv samples. Skipped color effects keep the same prefix so the output
    contract holds even when no filter changed a pixel.
    """
    prefix = canonical_scale_filter(context.source)
    chain = [part for part in (prefix, *filters) if part]
    body = ",".join(chain)
    if lut.applied and lut.filter is not None:
        if lut.opacity is not None and lut.opacity < 1.0:
            return _blend_graph(body, lut)
        body = f"{body},{lut.filter}" if body else lut.filter
    if not body:
        return None
    tail = "" if body.endswith(f",format={CANONICAL_PIX_FMT}") else f",format={CANONICAL_PIX_FMT}"
    return f"[vin]{body}{tail}[vout]"


def _blend_graph(body: str, lut: _LutPlan) -> str:
    """Build the donor split/LUT/blend subgraph for opacity below one."""
    assert lut.filter is not None and lut.opacity is not None
    head = f"[vin]{body}," if body else "[vin]"
    return (
        f"{head}split=2[lut3dsrc][lut3dbase];"
        f"[lut3dsrc]{lut.filter},format={CANONICAL_PIX_FMT}[lut3dfiltered];"
        f"[lut3dfiltered][lut3dbase]blend=all_mode=normal:"
        f"all_opacity={lut.opacity:.6f},format={CANONICAL_PIX_FMT}[vout]"
    )


def _entry(
    name: str,
    params: BaseModel,
    curves_applied: bool,
    curves_reason: str | None,
    lut: _LutPlan,
    resolved: Mapping[str, Mapping[str, Any]],
) -> AppliedEffect:
    """Build one manifest entry with typed profile params and resolved draws."""
    applied = True
    reason: str | None = None
    if name == "curves":
        applied, reason = curves_applied, curves_reason
    elif name == "lut3d":
        applied, reason = lut.applied, lut.reason
    data: dict[str, Any] = params.model_dump(mode="json")
    data.update(resolved.get(name, {}))
    return AppliedEffect(
        name=name,
        params=data,
        applied=applied,
        reason=None if applied else reason,
    )
