"""Active timeline stage: donor decisions, graph, manifest and QC plan.

This module keeps the merged speed/blend/repeat stage separate from the
registry-facing planners so both files stay within the engine size limit.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from video_uniq_engine.effects.plan import EffectContext, EffectPlan, source_geometry
from video_uniq_engine.effects.temporal_draws import (
    TimelineDraw,
    atempo_chain,
    repeat_mapping,
)
from video_uniq_engine.effects.temporal_graph import build_stage_graph
from video_uniq_engine.effects.timeline_context import (
    stage_audio_duration,
    stage_frame_count,
    stage_frame_rate,
)
from video_uniq_engine.schemas.effect.timeline_params import (
    FrameBlendParams,
    FrameRepeatParams,
    SpeedParams,
)
from video_uniq_engine.schemas.qc.models import FrameTimeline, QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = ["TimelineState", "plan_timeline_stage"]

_IDENTITY_SPEED = 1.0


class _Decision:
    """Applied flag, skip reason and block length of one timeline effect."""

    def __init__(self, applied: bool, reason: str | None = None, block: int = 0) -> None:
        self.applied = applied
        self.reason = reason
        self.block = block


class TimelineState:
    """Resolved decisions of one active timeline group."""

    def __init__(
        self,
        context: EffectContext,
        effects: dict[str, BaseModel],
        draws: TimelineDraw,
        roll: float,
    ) -> None:
        self.context = context
        self.draws = draws
        self.roll = roll
        self.base_frames = stage_frame_count(context)
        self.speed = _speed_decision(effects.get("speed"), draws.speed)
        self.blend = _blend_decision(effects.get("frame_blend"), draws, self.base_frames)
        self.repeat = _repeat_decision(
            effects.get("frame_repeat"),
            draws,
            self.base_frames - (1 if self.blend.applied else 0),
        )
        self.frames = _output_frames(self.base_frames, self.blend.applied, self.repeat)
        self.speed_factor = draws.speed if self.speed.applied else _IDENTITY_SPEED
        self.input_fps = stage_frame_rate(context)
        self.output_fps = self.input_fps * self.speed_factor
        self.changed = self.speed.applied or self.blend.applied or self.repeat.applied
        self.duration = (
            _duration(self.frames, self.output_fps) if self.changed else context.input_duration
        )

    def plan(self, entries: Sequence[tuple[str, BaseModel]]) -> EffectPlan:
        """Build the stage graph, manifest entries and QC expectations."""
        graph = build_stage_graph(self)
        applied = tuple(_entry(name, params, self) for name, params in entries)
        return _stage_plan(self, graph, applied)

    def extra(self, name: str) -> dict[str, Any]:
        """Return the resolved manifest values of one timeline effect."""
        common = {"group_skip_roll": _round(self.roll), "group_applied": True}
        if name == "speed":
            return {
                **common,
                "speed": _round(self.draws.speed),
                "atempo_chain": [_round(value) for value in atempo_chain(self.draws.speed)],
            }
        if name == "frame_blend":
            return {
                **common,
                "probability": _round(self.draws.blend_probability),
                "roll": _round(self.draws.blend_roll),
                "opacity": _optional_round(self.draws.blend_opacity),
            }
        mapping = list(repeat_mapping(self.draws.repetitions))
        return {
            **common,
            "probability": _round(self.draws.repeat_probability),
            "roll": _round(self.draws.repeat_roll),
            "num_frames": self.draws.num_frames,
            "repetitions": list(self.draws.repetitions),
            "mapping": mapping,
            "block": len(mapping),
        }


def plan_timeline_stage(
    context: EffectContext,
    entries: Sequence[tuple[str, BaseModel]],
    draws: TimelineDraw,
    roll: float,
) -> EffectPlan:
    """Plan an already-selected timeline group as one video stage."""
    return TimelineState(context, dict(entries), draws, roll).plan(entries)


def _speed_decision(params: BaseModel | None, speed: float) -> _Decision:
    """Decide whether the speed draw actually changes the timeline."""
    if params is None:
        return _Decision(False)
    assert isinstance(params, SpeedParams)
    if not params.speed_enabled:
        return _Decision(False, "disabled")
    if math.isclose(speed, _IDENTITY_SPEED, rel_tol=0.0, abs_tol=1e-12):
        return _Decision(False, "no_change")
    return _Decision(True)


def _blend_decision(
    params: BaseModel | None,
    draws: TimelineDraw,
    frames: int,
) -> _Decision:
    """Decide whether the blend probability and frame count allow ``tblend``."""
    if params is None:
        return _Decision(False)
    assert isinstance(params, FrameBlendParams)
    if not params.frame_blend_enabled:
        return _Decision(False, "disabled")
    if draws.blend_opacity is None:
        return _Decision(False, "probability_skip")
    if frames < 2:
        return _Decision(False, "insufficient_frames")
    return _Decision(True)


def _repeat_decision(
    params: BaseModel | None,
    draws: TimelineDraw,
    frames: int,
) -> _Decision:
    """Decide whether the repeat mapping fits and actually changes frames."""
    if params is None:
        return _Decision(False)
    assert isinstance(params, FrameRepeatParams)
    if not params.frame_repeat_enabled:
        return _Decision(False, "disabled")
    if draws.num_frames is None:
        return _Decision(False, "probability_skip")
    block = len(repeat_mapping(draws.repetitions))
    if block == 0 or frames < block:
        return _Decision(False, "insufficient_frames", block)
    if all(repeat == 1 for repeat in draws.repetitions):
        return _Decision(False, "no_change", block)
    return _Decision(True, block=block)


def _output_frames(base: int, blended: bool, repeat: _Decision) -> int:
    """Return the donor output frame count after blend and repeat."""
    frames = base - 1 if blended else base
    if repeat.applied and repeat.block > 0:
        frames = (frames // repeat.block) * repeat.block
    return max(0, frames)


def _duration(frames: int, fps: float) -> float:
    """Return the timeline duration of a rendered frame count."""
    return frames / fps if fps > 0 else 0.0


def _stage_plan(
    state: TimelineState,
    graph: str | None,
    entries: tuple[AppliedEffect, ...],
) -> EffectPlan:
    """Wrap an active timeline stage in the shared plan contract."""
    geometry = source_geometry(state.context)
    timeline = _frame_timeline(state)
    qc_profile = QcProfile(
        expected_geometry=geometry,
        audio="preserve",
        expected_duration=state.duration,
        expected_frame_count=state.frames,
        expected_fps=state.output_fps,
        expected_audio_duration=_audio_duration(state),
        frame_timelines=() if timeline is None else (timeline,),
    )
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=state.duration,
        geometry=geometry,
        qc_profile=qc_profile,
        applied_effects=entries,
    )


def _frame_timeline(state: TimelineState) -> FrameTimeline | None:
    """Return the exact output-to-source frame map when the stage changes time."""
    if not state.changed:
        return None
    grid_fps = state.context.segment_grid_fps
    return FrameTimeline(
        source_fps=state.input_fps,
        output_fps=state.output_fps,
        drop_first=state.blend.applied,
        block=len(repeat_mapping(state.draws.repetitions)) if state.repeat.applied else 0,
        frame_map=repeat_mapping(state.draws.repetitions) if state.repeat.applied else (),
        input_grid="segment" if grid_fps is not None else "uniform",
        grid_fps=grid_fps,
        grid_time_base=state.context.source.video_time_base if grid_fps is not None else None,
    )


def _audio_duration(state: TimelineState) -> float | None:
    """Return the expected audio duration of the stage."""
    if not state.context.has_audio:
        return None
    if state.speed.applied or state.repeat.applied:
        return state.duration
    return stage_audio_duration(state.context)


def _entry(name: str, params: BaseModel, state: TimelineState) -> AppliedEffect:
    """Build one timeline manifest entry with its resolved values."""
    decision = {
        "speed": state.speed,
        "frame_blend": state.blend,
        "frame_repeat": state.repeat,
    }[name]
    return AppliedEffect(
        name=name,
        params={**params.model_dump(mode="json"), **state.extra(name)},
        applied=decision.applied,
        reason=decision.reason,
    )


def _round(value: float) -> float:
    """Round one manifest value to the graph precision."""
    return round(value, 6)


def _optional_round(value: float | None) -> float | None:
    """Round an optional manifest value."""
    return None if value is None else _round(value)
