"""Effect planning and profile composition for one render."""

from __future__ import annotations

import math
from dataclasses import dataclass

from video_uniq_engine.effects import (
    EffectContext,
    EffectPlan,
    merge_qc_profiles,
    plan_effect,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect, Segment
from video_uniq_engine.utils.ffmpeg import setpts_strip_fps_supported

__all__ = ["ProfilePlan", "plan_profile"]


@dataclass(frozen=True)
class ProfilePlan:
    """All effects of one profile planned in order."""

    plans: tuple[EffectPlan, ...]
    segments: tuple[Segment, ...] | None
    expected_duration: float
    qc_profile: QcProfile
    effects: tuple[AppliedEffect, ...]


def plan_profile(
    source: MediaInfo,
    profile: Profile,
    seed: int,
    version: str,
) -> ProfilePlan:
    """Plan every effect in profile order and merge its timing/QC contract."""
    names: set[str] = set()
    plans: list[EffectPlan] = []
    applied: list[AppliedEffect] = []
    segments: tuple[Segment, ...] | None = None
    duration = source.timeline_duration
    duration_changed = False
    audio_available = source.has_audio
    strip_fps = setpts_strip_fps_supported(version)
    for effect in profile.effects:
        if effect.name in names:
            raise EngineError("invalid_job", f"duplicate effect: {effect.name}")
        names.add(effect.name)
        context = EffectContext(
            source=source,
            input_duration=duration,
            seed=seed,
            strip_fps=strip_fps,
            has_audio=audio_available,
        )
        plan = plan_effect(effect, context)
        segments = _merge_timeline(plan, segments, duration_changed)
        previous = duration
        duration = _validate_duration(plan, effect.name)
        duration_changed = duration_changed or not math.isclose(
            duration,
            previous,
            rel_tol=0.0,
            abs_tol=1e-12,
        )
        audio_available = audio_available and plan.qc_profile.audio != "drop"
        plans.append(plan)
        applied.append(AppliedEffect(name=effect.name, params=effect.params, applied=True))
    if not plans:
        raise EngineError("invalid_job", f"profile {profile.id} has no effects")
    return ProfilePlan(
        plans=tuple(plans),
        segments=segments,
        expected_duration=duration,
        qc_profile=merge_qc_profiles(plans),
        effects=tuple(applied),
    )


def _merge_timeline(
    plan: EffectPlan,
    segments: tuple[Segment, ...] | None,
    duration_changed: bool,
) -> tuple[Segment, ...] | None:
    """Accept at most one first temporal map and keep its segments."""
    if plan.segments is None:
        return segments
    if segments is not None:
        raise EngineError("invalid_job", "profile declares multiple temporal effects")
    if duration_changed:
        raise EngineError("invalid_job", "temporal effect must precede duration-changing effects")
    return plan.segments


def _validate_duration(plan: EffectPlan, effect_name: str) -> float:
    """Reject a plan with a non-finite or non-positive output duration."""
    duration = plan.expected_duration
    if not math.isfinite(duration) or duration <= 0:
        raise EngineError("invalid_job", f"effect {effect_name} has an invalid duration")
    return duration
