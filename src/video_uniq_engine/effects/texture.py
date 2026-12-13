"""Texture effects: three noise layers and the unsharp/blur filter.

The four donor effects share one ``seed + 300`` draw stream, so they are
planned as one stage in donor order. ``pixel_perturb`` is a separate donor
effect with its own ``seed + 880`` namespace and uses a seeded geq expression
instead of the process RNG.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from typing import Any, cast

from pydantic import BaseModel

from video_uniq_engine.effects.filter_graph import (
    compose_pixel_graph,
    format_float,
    pixel_plan,
    pixel_prefix,
    quote_value,
)
from video_uniq_engine.effects.params import effect_rng, effect_seed, ffmpeg_seed
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.effects.texture_draws import (
    PROBABILITY_SKIP,
    TextureDraw,
    draw_noise_dust,
    draw_noise_grain,
    draw_noise_main,
    draw_unsharp,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.models import EffectDefinition, EffectPlan
from video_uniq_engine.schemas.effect.params import (
    NoiseDustParams,
    NoiseGrainParams,
    NoiseMainParams,
    PixelPerturbParams,
    UnsharpParams,
)
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "PIXEL_PERTURB_NAME",
    "TEXTURE_EFFECT_DEFINITIONS",
    "TEXTURE_EFFECT_MODELS",
    "TEXTURE_EFFECT_NAMES",
    "TEXTURE_GROUP",
    "TEXTURE_ORDER",
    "plan_pixel_perturb",
    "plan_texture_effect",
    "plan_texture_group",
]

TEXTURE_GROUP = "texture"
PIXEL_PERTURB_NAME = "pixel_perturb"
TEXTURE_ORDER = ("noise_main", "noise_dust", "noise_grain", "unsharp")
TEXTURE_EFFECT_MODELS: dict[str, type[BaseModel]] = {
    "noise_main": NoiseMainParams,
    "noise_dust": NoiseDustParams,
    "noise_grain": NoiseGrainParams,
    "unsharp": UnsharpParams,
}
TEXTURE_EFFECT_NAMES = tuple(TEXTURE_EFFECT_MODELS)


def plan_texture_effect(context: EffectContext, params: BaseModel) -> EffectPlan:
    """Plan one texture effect through the shared donor draw stream."""
    name = next(
        (name for name, model in TEXTURE_EFFECT_MODELS.items() if isinstance(params, model)),
        None,
    )
    if name is None:
        raise EngineError("invalid_effect", f"unknown texture parameters: {type(params).__name__}")
    return plan_texture_group(context, ((name, params),))


def plan_texture_group(
    context: EffectContext,
    entries: Sequence[tuple[str, BaseModel]],
) -> EffectPlan:
    """Plan a texture recipe in donor draw order as one filter stage."""
    if not entries:
        raise EngineError("invalid_job", "texture group requires at least one effect")
    by_name = dict(entries)
    _reject_unknown(by_name, len(entries))
    rng = effect_rng(context.seed, TEXTURE_GROUP)
    seed = effect_seed(context.seed, TEXTURE_GROUP)
    draws: dict[str, TextureDraw] = {}
    for name in TEXTURE_ORDER:
        params = by_name.get(name)
        if params is None:
            continue
        draws[name] = _draw(name, params, rng, seed)
    filters = [draw.filter for draw in draws.values() if draw.filter is not None]
    return _texture_plan(context, entries, draws, filters)


def plan_pixel_perturb(context: EffectContext, params: PixelPerturbParams) -> EffectPlan:
    """Plan the seeded per-pixel luma perturbation with identity chroma."""
    rng = effect_rng(context.seed, PIXEL_PERTURB_NAME)
    probability = rng.uniform(
        params.pixel_perturb_probability_min,
        params.pixel_perturb_probability_max,
    )
    roll = rng.random()
    resolved: dict[str, Any] = {
        "probability": _round(probability),
        "roll": _round(roll),
    }
    applied = roll < probability
    reason: str | None = None
    filters: list[str] = []
    if applied:
        strength = rng.uniform(
            params.pixel_perturb_strength_min,
            params.pixel_perturb_strength_max,
        )
        seed = ffmpeg_seed(effect_seed(context.seed, PIXEL_PERTURB_NAME))
        filters.append(pixel_perturb_filter(strength, seed))
        resolved.update({"strength": _round(strength), "seed": seed})
    else:
        reason = PROBABILITY_SKIP
    graph = compose_pixel_graph(pixel_prefix(context), filters)
    entry = AppliedEffect(
        name=PIXEL_PERTURB_NAME,
        params={**params.model_dump(mode="json"), **resolved},
        applied=applied,
        reason=reason,
    )
    return pixel_plan(context, graph, (entry,))


def pixel_perturb_filter(strength: float, seed: int) -> str:
    """Build a deterministic geq luma perturbation with identity chroma."""
    hash_expr = f"abs(mod(sin((X*12.9898+Y*78.233+N*37.719+{seed})*0.001)*43758.5453,1))"
    luma = f"clip(lum(X,Y)+({hash_expr}-0.5)*{format_float(strength)},0,255)"
    return f"geq=lum={quote_value(luma)}:cb={quote_value('cb(X,Y)')}:cr={quote_value('cr(X,Y)')}"


def _draw(
    name: str,
    params: BaseModel,
    rng: random.Random,
    seed: int,
) -> TextureDraw:
    """Dispatch one donor-order draw to its effect implementation."""
    if name == "noise_main":
        return draw_noise_main(cast(NoiseMainParams, params), rng, seed)
    if name == "noise_dust":
        return draw_noise_dust(cast(NoiseDustParams, params), rng, seed)
    if name == "noise_grain":
        return draw_noise_grain(cast(NoiseGrainParams, params), rng, seed)
    return draw_unsharp(cast(UnsharpParams, params), rng)


def _texture_plan(
    context: EffectContext,
    entries: Sequence[tuple[str, BaseModel]],
    draws: Mapping[str, TextureDraw],
    filters: list[str],
) -> EffectPlan:
    """Build the texture stage plan and its per-effect manifest entries."""
    applied = tuple(
        AppliedEffect(
            name=name,
            params={**params.model_dump(mode="json"), **draws[name].resolved},
            applied=draws[name].applied,
            reason=draws[name].reason,
        )
        for name, params in entries
    )
    graph = compose_pixel_graph(pixel_prefix(context), filters)
    return pixel_plan(context, graph, applied)


def _reject_unknown(effects: Mapping[str, BaseModel], count: int) -> None:
    """Reject unknown names and duplicates before any RNG draw."""
    if len(effects) != count:
        raise EngineError("invalid_job", "texture group contains duplicate effects")
    unknown = sorted(name for name in effects if name not in TEXTURE_EFFECT_MODELS)
    if unknown:
        raise EngineError("unknown_effect", f"unknown texture effect: {unknown[0]}")


def _round(value: float) -> float:
    """Round a manifest value to the graph precision."""
    return round(value, 6)


TEXTURE_EFFECT_DEFINITIONS = {
    name: EffectDefinition(
        params_model=model,
        planner=plan_texture_effect,
        group=TEXTURE_GROUP,
    )
    for name, model in TEXTURE_EFFECT_MODELS.items()
}
