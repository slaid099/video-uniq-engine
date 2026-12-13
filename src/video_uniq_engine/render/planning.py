"""Effect planning and profile composition for one render."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from video_uniq_engine.effects import (
    EFFECT_REGISTRY,
    EffectContext,
    EffectPlan,
    merge_qc_profiles,
    plan_effect_group,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.schemas.effect.models import DctPrepass, ProfilePlan
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.schemas.result.models import AppliedEffect, Segment
from video_uniq_engine.utils.ffmpeg import setpts_strip_fps_supported

__all__ = ["ProfilePlan", "plan_profile"]


@dataclass
class _StageState:
    """Mutable planning state carried from one stage to the next."""

    duration: float
    audio_available: bool
    duration_changed: bool = False
    geometry: Geometry | None = None
    canonical: bool = False
    segments: tuple[Segment, ...] | None = None
    prepass: str | None = None
    prepass_dct: DctPrepass | None = None
    plans: list[EffectPlan] = field(default_factory=list)
    applied: list[AppliedEffect] = field(default_factory=list)


def plan_profile(
    source: MediaInfo,
    profile: Profile,
    seed: int,
    version: str,
) -> ProfilePlan:
    """Plan every effect in profile order and merge its timing/QC contract."""
    state = _StageState(
        duration=source.timeline_duration,
        audio_available=source.has_audio,
    )
    names: set[str] = set()
    strip_fps = setpts_strip_fps_supported(version)
    for index, group in enumerate(_effect_groups(profile.effects)):
        _reject_duplicates(group, names)
        context = _stage_context(
            source,
            state.duration,
            seed,
            strip_fps,
            state.audio_available,
            state.geometry,
            state.canonical,
        )
        _accept_plan(state, plan_effect_group(group, context), group, index)
    if not state.plans:
        raise EngineError("invalid_job", f"profile {profile.id} has no effects")
    return ProfilePlan(
        plans=tuple(state.plans),
        segments=state.segments,
        expected_duration=state.duration,
        qc_profile=merge_qc_profiles(state.plans),
        effects=tuple(state.applied),
        prepass_filter_complex=state.prepass,
        prepass_dct=state.prepass_dct,
    )


def _reject_duplicates(group: list[ProfileEffect], names: set[str]) -> None:
    """Reject a repeated effect name before any stage is planned."""
    for effect in group:
        if effect.name in names:
            raise EngineError("invalid_job", f"duplicate effect: {effect.name}")
        names.add(effect.name)


def _accept_plan(
    state: _StageState,
    plan: EffectPlan,
    group: list[ProfileEffect],
    index: int,
) -> None:
    """Merge one planned stage into the running profile contract."""
    state.prepass, state.prepass_dct = _merge_prepasses(
        plan,
        index,
        state.prepass,
        state.prepass_dct,
    )
    state.segments = _merge_timeline(plan, state.segments, state.duration_changed)
    previous = state.duration
    state.duration = _validate_duration(plan, group[0].name)
    state.duration_changed = state.duration_changed or not math.isclose(
        state.duration,
        previous,
        rel_tol=0.0,
        abs_tol=1e-12,
    )
    state.audio_available = state.audio_available and plan.qc_profile.audio != "drop"
    state.plans.append(plan)
    if plan.geometry is not None:
        state.geometry = plan.geometry
    state.canonical = state.canonical or plan.qc_profile.output_color is not None
    state.applied.extend(_group_entries(group, plan))


def _effect_groups(effects: tuple[ProfileEffect, ...]) -> list[list[ProfileEffect]]:
    """Collect every registry group into one stage at its first profile position.

    Effects in one group share a donor RNG stream and one filter stage, so
    splitting them would replay the stream and change every later draw.
    Ungrouped effects keep their profile order around those stages.
    """
    groups: list[list[ProfileEffect]] = []
    pending: dict[str, list[ProfileEffect]] = {}
    for effect in effects:
        definition = EFFECT_REGISTRY.get(effect.name)
        group = definition.group if definition is not None else None
        if group is not None and group in pending:
            pending[group].append(effect)
            continue
        groups.append([effect])
        if group is not None:
            pending[group] = groups[-1]
    return groups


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
    canonical: bool,
) -> EffectContext:
    """Build the planning context of one stage from the previous geometry."""
    return EffectContext(
        source=source,
        input_duration=duration,
        seed=seed,
        strip_fps=strip_fps,
        has_audio=has_audio,
        geometry=geometry,
        canonical=canonical,
    )


def _merge_prepasses(
    plan: EffectPlan,
    index: int,
    graph: str | None,
    dct: DctPrepass | None,
) -> tuple[str | None, DctPrepass | None]:
    """Accept at most one pre-pass, of either kind, from the first effect."""
    if plan.prepass_filter_complex is not None and plan.prepass_dct is not None:
        raise EngineError("invalid_job", "effect declares multiple pre-passes")
    if plan.prepass_filter_complex is None and plan.prepass_dct is None:
        return graph, dct
    if index != 0:
        raise EngineError("invalid_job", "pre-pass effect must be first in the profile")
    if graph is not None or dct is not None:
        raise EngineError("invalid_job", "profile declares multiple pre-pass effects")
    return plan.prepass_filter_complex, plan.prepass_dct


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
