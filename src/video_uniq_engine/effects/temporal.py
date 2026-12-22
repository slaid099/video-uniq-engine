"""Timeline effect planners: shared speed/blend/repeat stage and ghosting.

``speed``, ``frame_blend`` and ``frame_repeat`` share the donor ``seed + 200``
stream and run as one merged stage. ``frame_ghosting`` keeps its own
``seed + 205`` stream and runs in the donor shufflable phase, whose order is
drawn from ``seed + 50`` and always stays before the temporal stage.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from video_uniq_engine.effects.group import reject_unknown_effects
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    input_geometry,
    normalize_video_graph,
    source_geometry,
)
from video_uniq_engine.effects.temporal_draws import (
    GROUP_NAME,
    GROUP_SKIP_CHANCE,
    SHUFFLABLE_ORDER,
    SHUFFLE_SEED_OFFSET,
    TimelineDraw,
    atempo_chain,
    draw_timeline,
    group_roll,
    shufflable_order,
)
from video_uniq_engine.effects.temporal_stage import plan_timeline_stage
from video_uniq_engine.effects.timeline_context import (
    stage_audio_duration,
    stage_frame_count,
    stage_frame_rate,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.models import EffectDefinition
from video_uniq_engine.schemas.effect.timeline_params import (
    FrameBlendParams,
    FrameGhostingParams,
    FrameRepeatParams,
    SpeedParams,
)
from video_uniq_engine.schemas.qc.models import FrameTimeline, QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "FRAME_GHOSTING_NAME",
    "SHUFFLABLE_ORDER",
    "SHUFFLE_SEED_OFFSET",
    "TIMELINE_EFFECT_DEFINITIONS",
    "TIMELINE_EFFECT_MODELS",
    "TIMELINE_EFFECT_NAMES",
    "TIMELINE_GROUP",
    "TimelineDraw",
    "atempo_chain",
    "draw_timeline",
    "group_roll",
    "plan_frame_ghosting",
    "plan_timeline_effect",
    "plan_timeline_group",
    "shufflable_order",
]

TIMELINE_GROUP = "timeline"
FRAME_GHOSTING_NAME = "frame_ghosting"
TIMELINE_EFFECT_MODELS: dict[str, type[BaseModel]] = {
    "speed": SpeedParams,
    "frame_blend": FrameBlendParams,
    "frame_repeat": FrameRepeatParams,
}
TIMELINE_EFFECT_NAMES = tuple(TIMELINE_EFFECT_MODELS)
_TIMELINE_MODELS: Mapping[str, type[BaseModel]] = TIMELINE_EFFECT_MODELS


def plan_timeline_effect(context: EffectContext, params: BaseModel) -> EffectPlan:
    """Plan one timeline effect through the shared donor draw stream."""
    name = next(
        (name for name, model in TIMELINE_EFFECT_MODELS.items() if isinstance(params, model)),
        None,
    )
    if name is None:
        raise EngineError(
            "invalid_effect",
            f"unknown timeline parameters: {type(params).__name__}",
        )
    return plan_timeline_group(context, ((name, params),))


def plan_timeline_group(
    context: EffectContext,
    entries: Sequence[tuple[str, BaseModel]],
) -> EffectPlan:
    """Plan speed, blend and repeat in donor draw order as one video stage."""
    if not entries:
        raise EngineError("invalid_job", "timeline group requires at least one effect")
    by_name = dict(entries)
    reject_unknown_effects(by_name, len(entries), _TIMELINE_MODELS, TIMELINE_GROUP)
    roll = group_roll(context.seed, GROUP_NAME)
    if roll < GROUP_SKIP_CHANCE:
        return _skip_plan(
            context,
            entries,
            "group_skip",
            {"group_skip_roll": round(roll, 6)},
        )
    return plan_timeline_stage(context, entries, draw_timeline(context.seed, by_name), roll)


def plan_frame_ghosting(context: EffectContext, params: FrameGhostingParams) -> EffectPlan:
    """Plan the donor temporal ghost with its own skip and opacity streams."""
    if not params.frame_ghosting_enabled:
        return _skip_plan(context, (("frame_ghosting", params),), "disabled")
    roll = group_roll(context.seed, FRAME_GHOSTING_NAME)
    if roll < GROUP_SKIP_CHANCE:
        return _skip_plan(
            context,
            (("frame_ghosting", params),),
            "group_skip",
            {"group_skip_roll": round(roll, 6)},
        )
    extra = _ghosting_draws(context, params, roll)
    if extra["channel_skip"]:
        return _skip_plan(context, (("frame_ghosting", params),), "channel_skip", extra)
    frames = stage_frame_count(context)
    if frames < 2:
        return _skip_plan(
            context,
            (("frame_ghosting", params),),
            "insufficient_frames",
            extra,
        )
    return _ghosting_plan(context, params, frames, extra)


def _ghosting_draws(
    context: EffectContext,
    params: FrameGhostingParams,
    roll: float,
) -> dict[str, Any]:
    """Replay the donor channel-skip and opacity draws of frame ghosting."""
    rng = effect_rng(context.seed, FRAME_GHOSTING_NAME)
    threshold = rng.uniform(
        params.frame_ghosting_channel_skip_min,
        params.frame_ghosting_channel_skip_max,
    )
    channel_roll = rng.random()
    extra: dict[str, Any] = {
        "group_skip_roll": round(roll, 6),
        "group_applied": True,
        "channel_skip": channel_roll < threshold,
        "channel_skip_threshold": round(threshold, 6),
        "channel_skip_roll": round(channel_roll, 6),
    }
    if not extra["channel_skip"]:
        extra["opacity"] = round(
            rng.uniform(
                params.frame_ghosting_opacity_min,
                params.frame_ghosting_opacity_max,
            ),
            6,
        )
    return extra


def _ghosting_plan(
    context: EffectContext,
    params: FrameGhostingParams,
    frames: int,
    extra: Mapping[str, Any],
) -> EffectPlan:
    """Build an active ``tblend`` stage that drops the first source frame."""
    output_frames = frames - 1
    fps = stage_frame_rate(context)
    duration = output_frames / fps
    geometry = source_geometry(context)
    opacity = float(extra["opacity"])
    graph = f"[vin]tblend=all_mode=average:all_opacity={opacity:.6f}[vout]"
    entry = AppliedEffect(
        name=FRAME_GHOSTING_NAME,
        params={**params.model_dump(mode="json"), **extra},
        applied=True,
        reason=None,
    )
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=duration,
        geometry=geometry,
        qc_profile=QcProfile(
            expected_geometry=geometry,
            audio="preserve",
            expected_duration=duration,
            expected_frame_count=output_frames,
            expected_fps=fps,
            expected_audio_duration=stage_audio_duration(context) if context.has_audio else None,
            frame_timelines=(
                FrameTimeline(
                    source_fps=fps,
                    output_fps=fps,
                    drop_first=True,
                    input_grid="segment" if context.segment_grid_fps is not None else "uniform",
                    grid_fps=context.segment_grid_fps,
                ),
            ),
        ),
        applied_effects=(entry,),
    )


def _skip_plan(
    context: EffectContext,
    entries: Sequence[tuple[str, BaseModel]],
    reason: str,
    extra: Mapping[str, Any] | None = None,
) -> EffectPlan:
    """Build an explicit identity plan carrying per-effect skip reasons."""
    geometry = source_geometry(context)
    current = input_geometry(context)
    frames = stage_frame_count(context)
    applied = tuple(
        AppliedEffect(
            name=name,
            params={**params.model_dump(mode="json"), **(extra or {})},
            applied=False,
            reason=reason,
        )
        for name, params in entries
    )
    return EffectPlan(
        segments=None,
        filter_complex=normalize_video_graph(current.width, current.height),
        expected_duration=context.input_duration,
        geometry=geometry,
        qc_profile=QcProfile(
            expected_geometry=geometry,
            audio="preserve",
            expected_duration=context.input_duration,
            expected_frame_count=frames,
            expected_fps=stage_frame_rate(context),
            expected_audio_duration=stage_audio_duration(context) if context.has_audio else None,
        ),
        applied_effects=applied,
    )


TIMELINE_EFFECT_DEFINITIONS = {
    name: EffectDefinition(
        params_model=model,
        planner=plan_timeline_effect,
        group=TIMELINE_GROUP,
    )
    for name, model in TIMELINE_EFFECT_MODELS.items()
}


FRAME_GHOSTING_DEFINITION = EffectDefinition(
    params_model=FrameGhostingParams,
    planner=plan_frame_ghosting,
)
