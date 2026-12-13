"""Frequency effects: dilation, erosion and edge detection.

The three donor effects share one ``seed + 400`` draw stream and one stage.
``edge_detect`` keeps the donor default-off flag, but once a profile enables it
the filter always runs: the donor configuration defaulted its own probability
to zero, which made the enabled branch an unreachable stub.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from pydantic import BaseModel

from video_uniq_engine.effects.filter_graph import (
    compose_pixel_graph,
    format_float,
    pixel_plan,
    pixel_prefix,
)
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.models import EffectDefinition, EffectPlan
from video_uniq_engine.schemas.effect.params import (
    DilateParams,
    EdgeDetectParams,
    ErodeParams,
)
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "FREQUENCY_EFFECT_DEFINITIONS",
    "FREQUENCY_EFFECT_MODELS",
    "FREQUENCY_EFFECT_NAMES",
    "FREQUENCY_GROUP",
    "FREQUENCY_ORDER",
    "plan_frequency_effect",
    "plan_frequency_group",
]

FREQUENCY_GROUP = "frequency"
FREQUENCY_ORDER = ("dilate", "erode", "edge_detect")
PROBABILITY_SKIP = "probability_skip"
DISABLED_BY_DEFAULT = "disabled_by_default"
FREQUENCY_EFFECT_MODELS: dict[str, type[BaseModel]] = {
    "dilate": DilateParams,
    "erode": ErodeParams,
    "edge_detect": EdgeDetectParams,
}
FREQUENCY_EFFECT_NAMES = tuple(FREQUENCY_EFFECT_MODELS)


@dataclass(frozen=True)
class _FrequencyDraw:
    """One resolved frequency draw."""

    filter: str | None
    resolved: dict[str, Any]
    applied: bool
    reason: str | None = None


def plan_frequency_effect(context: EffectContext, params: BaseModel) -> EffectPlan:
    """Plan one frequency effect through the shared donor draw stream."""
    name = next(
        (name for name, model in FREQUENCY_EFFECT_MODELS.items() if isinstance(params, model)),
        None,
    )
    if name is None:
        raise EngineError(
            "invalid_effect",
            f"unknown frequency parameters: {type(params).__name__}",
        )
    return plan_frequency_group(context, ((name, params),))


def plan_frequency_group(
    context: EffectContext,
    entries: Sequence[tuple[str, BaseModel]],
) -> EffectPlan:
    """Plan a frequency recipe in donor draw order as one filter stage."""
    if not entries:
        raise EngineError("invalid_job", "frequency group requires at least one effect")
    by_name = dict(entries)
    _reject_unknown(by_name, len(entries))
    rng = effect_rng(context.seed, FREQUENCY_GROUP)
    draws = {name: _draw(name, by_name[name], rng) for name in FREQUENCY_ORDER if name in by_name}
    filters = [draw.filter for draw in draws.values() if draw.filter is not None]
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


def _draw(name: str, params: BaseModel, rng: random.Random) -> _FrequencyDraw:
    """Dispatch one frequency draw."""
    if name == "dilate":
        dilate = cast(DilateParams, params)
        return _draw_morphology(
            rng,
            "dilation",
            dilate.dilate_probability_min,
            dilate.dilate_probability_max,
            dilate.dilate_threshold_min,
            dilate.dilate_threshold_max,
        )
    if name == "erode":
        erode = cast(ErodeParams, params)
        return _draw_morphology(
            rng,
            "erosion",
            erode.erode_probability_min,
            erode.erode_probability_max,
            erode.erode_threshold_min,
            erode.erode_threshold_max,
        )
    return _draw_edge_detect(cast(EdgeDetectParams, params), rng)


def _draw_morphology(
    rng: random.Random,
    filter_name: str,
    probability_min: float,
    probability_max: float,
    threshold_min: int,
    threshold_max: int,
) -> _FrequencyDraw:
    """Draw the probability, roll and luma-only threshold of one morphology."""
    probability = rng.uniform(probability_min, probability_max)
    roll = rng.random()
    resolved: dict[str, Any] = {"probability": _round(probability), "roll": _round(roll)}
    if roll >= probability:
        return _FrequencyDraw(None, resolved, False, PROBABILITY_SKIP)
    threshold = rng.randint(threshold_min, threshold_max)
    resolved["threshold"] = threshold
    graph = f"{filter_name}=threshold0={threshold}:threshold1=0:threshold2=0"
    return _FrequencyDraw(graph, resolved, True)


def _draw_edge_detect(params: EdgeDetectParams, rng: random.Random) -> _FrequencyDraw:
    """Draw the donor wires thresholds, or record the default-off skip."""
    if not params.edge_detect_enabled:
        return _FrequencyDraw(None, {"enabled": False}, False, DISABLED_BY_DEFAULT)
    low = rng.uniform(0.05, 0.15)
    high = rng.uniform(0.2, 0.4)
    resolved = {"enabled": True, "low": _round(low), "high": _round(high), "mode": "wires"}
    graph = f"edgedetect=low={format_float(low)}:high={format_float(high)}:mode=wires"
    return _FrequencyDraw(graph, resolved, True)


def _reject_unknown(effects: Mapping[str, BaseModel], count: int) -> None:
    """Reject unknown names and duplicates before any RNG draw."""
    if len(effects) != count:
        raise EngineError("invalid_job", "frequency group contains duplicate effects")
    unknown = sorted(name for name in effects if name not in FREQUENCY_EFFECT_MODELS)
    if unknown:
        raise EngineError("unknown_effect", f"unknown frequency effect: {unknown[0]}")


def _round(value: float) -> float:
    """Round a manifest value to the graph precision."""
    return round(value, 6)


FREQUENCY_EFFECT_DEFINITIONS = {
    name: EffectDefinition(
        params_model=model,
        planner=plan_frequency_effect,
        group=FREQUENCY_GROUP,
    )
    for name, model in FREQUENCY_EFFECT_MODELS.items()
}
