"""Effect planning and profile composition for one render."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from video_uniq_engine.effects import (
    EffectPlan,
    merge_qc_profiles,
    plan_effect_group,
)
from video_uniq_engine.effects.effect_order import effect_groups
from video_uniq_engine.effects.plan import resolution_cover_crop_graph
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import Profile, build_stage_context
from video_uniq_engine.render.timemap import last_frame_map, time_map_digest
from video_uniq_engine.schemas.effect.models import AudioReplacePrepass, DctPrepass, ProfilePlan
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.assets import OverlayAssetPool
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile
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
    frames: int | None = None
    fps: float | None = None
    audio_duration: float | None = None
    constant_frame_rate: bool = True
    source_start: float = 0.0
    source_duration: float | None = None
    prepass: str | None = None
    prepass_dct: DctPrepass | None = None
    prepass_audio: AudioReplacePrepass | None = None
    provides_audio: bool = False
    plans: list[EffectPlan] = field(default_factory=list)
    applied: list[AppliedEffect] = field(default_factory=list)


def plan_profile(
    source: MediaInfo,
    profile: Profile,
    seed: int,
    version: str,
    overlay_pool: OverlayAssetPool | None = None,
) -> ProfilePlan:
    """Plan every effect in profile order and merge its timing/QC contract.

    A profile that carries a resolution class gets one leading scale-to-cover
    and crop stage, so every later effect plans against the class frame.
    """
    state = _StageState(
        duration=source.timeline_duration,
        audio_available=source.has_audio,
        frames=source.frame_count,
        fps=source.fps,
        audio_duration=source.audio_duration,
    )
    if not profile.effects:
        raise EngineError("invalid_job", f"profile {profile.id} has no effects", "plan")
    prefix = _resolution_prefix_plan(profile, source)
    if prefix is not None:
        state.plans.append(prefix)
        state.geometry = prefix.geometry
    names: set[str] = set()
    strip_fps = setpts_strip_fps_supported(version)
    try:
        for index, group in enumerate(effect_groups(profile.effects, seed)):
            _reject_duplicates(group, names)
            context = build_stage_context(
                source,
                state.duration,
                seed,
                strip_fps,
                state.audio_available,
                state.geometry,
                state.canonical,
                state.frames,
                state.fps,
                state.audio_duration,
                state.constant_frame_rate,
                profile.id,
                overlay_pool,
            )
            _accept_plan(state, plan_effect_group(group, context), group, index)
    except EngineError as exc:
        if exc.step != "internal":
            raise
        raise EngineError(exc.code, exc.message, "plan") from exc
    if not state.plans:
        raise EngineError("invalid_job", f"profile {profile.id} has no effects", "plan")
    return _profile_plan(state, merge_qc_profiles(state.plans))


def _resolution_prefix_plan(profile: Profile, source: MediaInfo) -> EffectPlan | None:
    """Return the leading class-normalization stage, or ``None`` for a bare recipe."""
    target = profile.target_geometry
    if target is None:
        return None
    return EffectPlan(
        segments=None,
        filter_complex=resolution_cover_crop_graph(target.width, target.height),
        expected_duration=source.timeline_duration,
        geometry=target,
        qc_profile=QcProfile(expected_geometry=target),
    )


def _profile_plan(state: _StageState, qc_profile: QcProfile) -> ProfilePlan:
    """Build the immutable plan document from the final stage state."""
    return ProfilePlan(
        plans=tuple(state.plans),
        segments=state.segments,
        expected_duration=state.duration,
        qc_profile=qc_profile,
        effects=tuple(state.applied),
        prepass_filter_complex=state.prepass,
        prepass_dct=state.prepass_dct,
        prepass_audio=state.prepass_audio,
        source_start=state.source_start,
        source_duration=state.source_duration,
        frame_map=last_frame_map(qc_profile.frame_timelines),
        time_map_digest=time_map_digest(
            qc_profile.frame_timelines,
            state.segments,
            state.source_start,
        ),
        provides_audio=state.provides_audio,
        encoding=next(
            (plan.encoding for plan in state.plans if plan.encoding is not None),
            None,
        ),
    )


def _reject_duplicates(group: list[ProfileEffect], names: set[str]) -> None:
    """Reject a repeated effect name before any stage is planned."""
    for effect in group:
        if effect.name in names:
            raise EngineError("invalid_job", f"duplicate effect: {effect.name}", "plan")
        names.add(effect.name)


def _accept_plan(
    state: _StageState,
    plan: EffectPlan,
    group: list[ProfileEffect],
    index: int,
) -> None:
    """Merge one planned stage into the running profile contract."""
    state.prepass, state.prepass_dct, state.prepass_audio = _merge_prepasses(
        plan,
        index,
        state.prepass,
        state.prepass_dct,
        state.prepass_audio,
    )
    _merge_input_trim(plan, state)
    state.segments = _merge_timeline(plan, state.segments, state.duration_changed)
    previous = state.duration
    state.duration = _validate_duration(plan, group[0].name)
    changed = not math.isclose(
        state.duration,
        previous,
        rel_tol=0.0,
        abs_tol=1e-12,
    )
    if changed and plan.source_duration is None:
        state.duration_changed = True
    if plan.qc_profile.audio == "drop":
        state.audio_available = False
    else:
        state.audio_available = state.audio_available or plan.provides_audio
    state.provides_audio = state.provides_audio or plan.provides_audio
    state.constant_frame_rate = state.constant_frame_rate and plan.segments is None
    state.plans.append(plan)
    if plan.geometry is not None:
        state.geometry = plan.geometry
    state.canonical = state.canonical or plan.qc_profile.output_color is not None
    state.frames = _stage_frames(plan, state.frames, changed)
    if plan.qc_profile.expected_fps is not None:
        state.fps = plan.qc_profile.expected_fps
    if plan.qc_profile.expected_audio_duration is not None:
        state.audio_duration = plan.qc_profile.expected_audio_duration
    state.applied.extend(_group_entries(group, plan))


def _merge_input_trim(plan: EffectPlan, state: _StageState) -> None:
    """Accept one input interval owned by ``time_trim`` and place it first.

    ``-ss``/``-t`` apply to the main input before every filter, so an earlier
    non-prepass stage cannot be planned against a different duration. A
    duration-preserving stage, such as a crop, is harmless because its plan
    does not depend on the timeline.
    """
    if plan.source_duration is None:
        if plan.source_start > 0:
            raise EngineError("invalid_job", "input trim requires a source duration", "plan")
        return
    if state.source_duration is not None:
        raise EngineError("invalid_job", "profile declares multiple input trims", "plan")
    if state.duration_changed:
        raise EngineError(
            "invalid_job",
            "input trim must precede duration-changing effects",
            "plan",
        )
    state.source_start = plan.source_start
    state.source_duration = plan.source_duration


def _stage_frames(
    plan: EffectPlan,
    frames: int | None,
    duration_changed: bool,
) -> int | None:
    """Carry the exact frame count when a stage reports or preserves it."""
    expected = plan.qc_profile.expected_frame_count
    if expected is not None:
        return expected
    if duration_changed:
        return None
    return frames


def _group_entries(
    group: list[ProfileEffect],
    plan: EffectPlan,
) -> tuple[AppliedEffect, ...]:
    """Return the manifest entries a stage produced for its profile effects."""
    if plan.applied_effects is not None:
        return plan.applied_effects
    effect = group[0]
    return (AppliedEffect(name=effect.name, params=effect.params, applied=True),)


def _merge_prepasses(
    plan: EffectPlan,
    index: int,
    graph: str | None,
    dct: DctPrepass | None,
    audio: AudioReplacePrepass | None,
) -> tuple[str | None, DctPrepass | None, AudioReplacePrepass | None]:
    """Accept at most one pre-pass, of any kind, from the first effect."""
    declared = sum(
        value is not None
        for value in (plan.prepass_filter_complex, plan.prepass_dct, plan.prepass_audio)
    )
    if declared == 0:
        return graph, dct, audio
    if declared > 1:
        raise EngineError("invalid_job", "effect declares multiple pre-passes", "plan")
    if index != 0:
        raise EngineError("invalid_job", "pre-pass effect must be first in the profile", "plan")
    if graph is not None or dct is not None or audio is not None:
        raise EngineError("invalid_job", "profile declares multiple pre-pass effects", "plan")
    return plan.prepass_filter_complex, plan.prepass_dct, plan.prepass_audio


def _merge_timeline(
    plan: EffectPlan,
    segments: tuple[Segment, ...] | None,
    duration_changed: bool,
) -> tuple[Segment, ...] | None:
    """Accept at most one segment map before any non-trim duration change."""
    if plan.segments is None:
        return segments
    if segments is not None:
        raise EngineError("invalid_job", "profile declares multiple temporal effects", "plan")
    if duration_changed:
        raise EngineError(
            "invalid_job",
            "segment map must precede duration-changing effects",
            "plan",
        )
    return plan.segments


def _validate_duration(plan: EffectPlan, effect_name: str) -> float:
    """Reject a plan with a non-finite or non-positive output duration."""
    duration = plan.expected_duration
    if not math.isfinite(duration) or duration <= 0:
        raise EngineError("invalid_job", f"effect {effect_name} has an invalid duration", "plan")
    return duration
