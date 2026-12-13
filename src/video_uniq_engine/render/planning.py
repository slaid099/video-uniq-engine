"""Effect planning and profile composition for one render."""

from __future__ import annotations

import math

from video_uniq_engine.effects import (
    EFFECT_REGISTRY,
    EffectContext,
    EffectPlan,
    merge_qc_profiles,
    plan_effect_group,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.schemas.effect.models import ProfilePlan
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.schemas.result.models import AppliedEffect, Segment
from video_uniq_engine.utils.ffmpeg import setpts_strip_fps_supported

__all__ = ["ProfilePlan", "plan_profile"]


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
    prepass: str | None = None
    duration = source.timeline_duration
    duration_changed = False
    audio_available = source.has_audio
    stage_geometry: Geometry | None = None
    strip_fps = setpts_strip_fps_supported(version)
    for index, group in enumerate(_effect_groups(profile.effects)):
        for effect in group:
            if effect.name in names:
                raise EngineError("invalid_job", f"duplicate effect: {effect.name}")
            names.add(effect.name)
        context = _stage_context(source, duration, seed, strip_fps, audio_available, stage_geometry)
        plan = plan_effect_group(group, context)
        prepass = _merge_prepass(plan, index, prepass)
        segments = _merge_timeline(plan, segments, duration_changed)
        previous = duration
        duration = _validate_duration(plan, group[0].name)
        duration_changed = duration_changed or not math.isclose(
            duration,
            previous,
            rel_tol=0.0,
            abs_tol=1e-12,
        )
        audio_available = audio_available and plan.qc_profile.audio != "drop"
        plans.append(plan)
        if plan.geometry is not None:
            stage_geometry = plan.geometry
        applied.extend(_group_entries(group, plan))
    if not plans:
        raise EngineError("invalid_job", f"profile {profile.id} has no effects")
    return ProfilePlan(
        plans=tuple(plans),
        segments=segments,
        expected_duration=duration,
        qc_profile=merge_qc_profiles(plans),
        effects=tuple(applied),
        prepass_filter_complex=prepass,
    )


def _effect_groups(effects: tuple[ProfileEffect, ...]) -> list[list[ProfileEffect]]:
    """Collect every color effect into one stage at its first profile position.

    All color effects share one donor RNG stream and one merged ``eq`` filter,
    so splitting them across stages would replay the stream and change every
    later draw. Non-color effects keep their profile order around that stage.
    """
    color = [effect for effect in effects if _is_color(effect.name)]
    if not color:
        return [[effect] for effect in effects]
    groups: list[list[ProfileEffect]] = []
    placed = False
    for effect in effects:
        if _is_color(effect.name):
            if not placed:
                groups.append(color)
                placed = True
            continue
        groups.append([effect])
    return groups


def _is_color(name: str) -> bool:
    """Return whether one registered effect belongs to the shared color stage."""
    definition = EFFECT_REGISTRY.get(name)
    return definition is not None and definition.group == "color"


def _group_entries(
    group: list[ProfileEffect],
    plan: EffectPlan,
) -> tuple[AppliedEffect, ...]:
    """Return the manifest entries a stage produced for its profile effects."""
    if plan.applied_effects is not None:
        return plan.applied_effects
    effect = group[0]
    return (AppliedEffect(name=effect.name, params=effect.params, applied=True),)


def _stage_context(
    source: MediaInfo,
    duration: float,
    seed: int,
    strip_fps: bool,
    has_audio: bool,
    geometry: Geometry | None,
) -> EffectContext:
    """Build the planning context of one stage from the previous geometry."""
    return EffectContext(
        source=source,
        input_duration=duration,
        seed=seed,
        strip_fps=strip_fps,
        has_audio=has_audio,
        geometry=geometry,
    )


def _merge_prepass(plan: EffectPlan, index: int, current: str | None) -> str | None:
    """Accept at most one pre-pass and only from the first profile effect."""
    prepass = plan.prepass_filter_complex
    if prepass is None:
        return current
    if current is not None:
        raise EngineError("invalid_job", "profile declares multiple pre-pass effects")
    if index != 0:
        raise EngineError("invalid_job", "pre-pass effect must be first in the profile")
    return prepass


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
