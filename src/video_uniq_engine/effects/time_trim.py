"""Deterministic ``time_trim``: input interval planning through ``-ss``/``-t``.

The donor draws one start and one end from either absolute seconds (when the
matching ``*_seconds_max`` is positive) or a fraction of the duration. The
total trim is capped at 25% of the input and the remaining interval at no less
than 0.1 s; an input that cannot satisfy that is an explicit no-op.
"""

from __future__ import annotations

import random

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    input_geometry,
    normalize_video_graph,
    source_geometry,
)
from video_uniq_engine.effects.temporal_draws import trimmed_frame_count
from video_uniq_engine.effects.timeline_context import stage_frame_count, stage_frame_rate
from video_uniq_engine.schemas.effect.timeline_models import TrimDecision
from video_uniq_engine.schemas.effect.timeline_params import TimeTrimParams
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = ["TrimDecision", "compute_time_trim", "plan_time_trim"]

_EFFECT_NAME = "time_trim"
_MAX_TRIM_FRACTION = 0.25
_MIN_OUTPUT_SECONDS = 0.1


def compute_time_trim(
    duration: float,
    params: TimeTrimParams,
    seed: int,
) -> TrimDecision:
    """Compute the donor start/end trim and apply both safety caps.

    Args:
        duration: Input timeline duration in seconds.
        params: Validated effect parameters.
        seed: Job seed; the effect derives its own ``seed + 1300`` stream.

    Returns:
        The applied interval, or an explicit skip with a machine-readable
        reason when the input is too short or the draw changed nothing.
    """
    if not params.time_trim_enabled:
        return TrimDecision(0.0, 0.0, duration, False, "disabled")
    if duration <= _MIN_OUTPUT_SECONDS:
        return TrimDecision(0.0, 0.0, duration, False, "insufficient_duration")
    rng = effect_rng(seed, _EFFECT_NAME)
    start, end = _draw_interval(duration, params, rng)
    start, end = _limit_total(duration, start, end)
    if duration - start - end < _MIN_OUTPUT_SECONDS:
        return TrimDecision(0.0, 0.0, duration, False, "insufficient_duration")
    if start <= 0.0 and end <= 0.0:
        return TrimDecision(0.0, 0.0, duration, False, "no_change")
    return TrimDecision(start, end, duration, True)


def plan_time_trim(context: EffectContext, params: TimeTrimParams) -> EffectPlan:
    """Plan the input interval, its manifest entry and QC expectations."""
    decision = compute_time_trim(context.input_duration, params, context.seed)
    output = decision.output_duration if decision.applied else context.input_duration
    fps = stage_frame_rate(context)
    frames = (
        trimmed_frame_count(output, fps) if decision.applied else stage_frame_count(context, fps)
    )
    audio = _expected_audio(context, decision, output)
    geometry = source_geometry(context)
    current = input_geometry(context)
    entry = AppliedEffect(
        name=_EFFECT_NAME,
        params={**params.model_dump(mode="json"), **_resolved(decision)},
        applied=decision.applied,
        reason=decision.reason,
    )
    return EffectPlan(
        segments=None,
        filter_complex=normalize_video_graph(current.width, current.height),
        expected_duration=output,
        geometry=geometry,
        qc_profile=QcProfile(
            expected_geometry=geometry,
            audio="preserve",
            expected_duration=output,
            expected_frame_count=frames,
            expected_fps=fps,
            expected_audio_duration=audio,
            source_start=decision.start if decision.applied else 0.0,
            frame_count_tolerance=1 if decision.applied else 0,
        ),
        applied_effects=(entry,),
        source_start=decision.start if decision.applied else 0.0,
        source_duration=output if decision.applied else None,
    )


def _expected_audio(
    context: EffectContext,
    decision: TrimDecision,
    output: float,
) -> float | None:
    """Return the audio length left by the input interval."""
    if not context.has_audio:
        return None
    audio = (
        context.input_audio_duration
        if context.input_audio_duration is not None
        else context.input_duration
    )
    if not decision.applied:
        return audio
    remaining = min(audio, decision.start + output) - decision.start
    return remaining if remaining > 0 else None


def _draw_interval(
    duration: float,
    params: TimeTrimParams,
    rng: random.Random,
) -> tuple[float, float]:
    """Replay the donor seconds-or-intensity draws in its exact order."""
    use_seconds = params.time_trim_start_seconds_max > 0 or params.time_trim_end_seconds_max > 0
    if use_seconds:
        start = (
            rng.uniform(
                params.time_trim_start_seconds_min,
                params.time_trim_start_seconds_max,
            )
            if params.time_trim_start_seconds_max > 0
            else 0.0
        )
        end = (
            rng.uniform(
                params.time_trim_end_seconds_min,
                params.time_trim_end_seconds_max,
            )
            if params.time_trim_end_seconds_max > 0
            else 0.0
        )
        return start, end
    start = duration * rng.uniform(
        params.time_trim_start_intensity_min,
        params.time_trim_start_intensity_max,
    )
    end = duration * rng.uniform(
        params.time_trim_end_intensity_min,
        params.time_trim_end_intensity_max,
    )
    return start, end


def _limit_total(duration: float, start: float, end: float) -> tuple[float, float]:
    """Scale a trim that exceeds the donor 25% duration cap."""
    total = start + end
    max_total = duration * _MAX_TRIM_FRACTION
    if total > max_total and total > 0:
        scale = max_total / total
        return start * scale, end * scale
    return start, end


def _resolved(decision: TrimDecision) -> dict[str, float | bool]:
    """Return the manifest view of one resolved interval."""
    output = decision.output_duration if decision.applied else decision.duration
    return {
        "start": round(decision.start, 6),
        "end": round(decision.end, 6),
        "source_start": round(decision.start, 6),
        "source_duration": round(output, 6),
        "trim_fraction": round((decision.start + decision.end) / decision.duration, 6)
        if decision.duration > 0
        else 0.0,
        "input_interval": decision.applied,
    }
