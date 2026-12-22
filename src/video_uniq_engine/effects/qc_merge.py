"""Merge per-effect QC expectations along one planned stage chain."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from video_uniq_engine.effects.qc_expectations import merge_expectations
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.models import EffectPlan
from video_uniq_engine.schemas.qc.models import (
    FrameTimeline,
    OutputColor,
    QcProfile,
)

__all__ = ["merge_expectations", "merge_qc_profiles"]


def merge_qc_profiles(plans: Sequence[EffectPlan]) -> QcProfile:
    """Merge per-effect QC expectations along the planned stage chain.

    The merged contract expects the final stage geometry, which must still be
    even. Every frame timeline is kept in profile order so QC can chain exact
    maps back to the source.
    """
    for plan in plans:
        QcProfile.model_validate(plan.qc_profile.model_dump())
    timelines = [timeline for plan in plans for timeline in plan.qc_profile.frame_timelines]
    has_segments = any(plan.segments is not None for plan in plans)
    return QcProfile.model_validate(_profile_fields(plans, timelines, has_segments))


def _profile_fields(
    plans: Sequence[EffectPlan],
    timelines: Sequence[FrameTimeline],
    has_segments: bool,
) -> dict[str, object]:
    """Build every merged profile field so Pydantic re-validates the result."""
    geometries = [plan.geometry for plan in plans if plan.geometry is not None]
    final_geometry = geometries[-1] if geometries else None
    if final_geometry is not None and (
        final_geometry.width % 2 != 0 or final_geometry.height % 2 != 0
    ):
        raise EngineError("invalid_job", "profile output geometry must be even")
    fields: dict[str, object] = {
        "temporal_mapping": "segment_map" if has_segments else "identity",
        "expected_geometry": final_geometry,
        "audio": _audio(plans),
        "intentional_solid_windows": tuple(
            window for plan in plans for window in plan.qc_profile.intentional_solid_windows
        ),
        "output_color": _output_color(plans),
        "color_adjusted": any(plan.qc_profile.color_adjusted for plan in plans),
        "expected_duration": _last_duration(plans),
        "expected_frame_count": _last_frame_count(plans),
        "expected_fps": _last_fps(plans),
        "expected_audio_duration": _last_audio_duration(plans),
        "expected_audio_streams": _last_audio_streams(plans),
        "expected_audio_sample_rate": _last_audio_sample_rate(plans),
        "expected_audio_channels": _last_audio_channels(plans),
        "expected_audio_channel_layout": _last_audio_channel_layout(plans),
        "source_start": _source_start(plans),
        "frame_timelines": tuple(timelines),
        "frame_count_tolerance": _frame_count_tolerance(plans),
        "expect": merge_expectations([plan.qc_profile.expect for plan in plans]),
        "flicker_ydif": plans[-1].qc_profile.flicker_ydif,
        "flicker_fraction": plans[-1].qc_profile.flicker_fraction,
        "flicker_source_ratio": plans[-1].qc_profile.flicker_source_ratio,
        "audio_silence_lufs": plans[-1].qc_profile.audio_silence_lufs,
        "audio_peak_dbfs": plans[-1].qc_profile.audio_peak_dbfs,
    }
    return fields


def _audio(plans: Sequence[EffectPlan]) -> Literal["preserve", "drop"]:
    """Return whether the merged profile must keep or drop the audio stream."""
    return "drop" if any(plan.qc_profile.audio == "drop" for plan in plans) else "preserve"


def _output_color(plans: Sequence[EffectPlan]) -> OutputColor | None:
    """Return the output color contract of the last stage that declares one."""
    return next(
        (
            plan.qc_profile.output_color
            for plan in reversed(plans)
            if plan.qc_profile.output_color is not None
        ),
        None,
    )


def _last_duration(plans: Sequence[EffectPlan]) -> float | None:
    """Return the last duration expected by any stage."""
    return next(
        (
            plan.qc_profile.expected_duration
            for plan in reversed(plans)
            if plan.qc_profile.expected_duration is not None
        ),
        None,
    )


def _last_frame_count(plans: Sequence[EffectPlan]) -> int | None:
    """Return the last frame count expected by any stage."""
    return next(
        (
            plan.qc_profile.expected_frame_count
            for plan in reversed(plans)
            if plan.qc_profile.expected_frame_count is not None
        ),
        None,
    )


def _last_fps(plans: Sequence[EffectPlan]) -> float | None:
    """Return the last output rate expected by any stage."""
    return next(
        (
            plan.qc_profile.expected_fps
            for plan in reversed(plans)
            if plan.qc_profile.expected_fps is not None
        ),
        None,
    )


def _last_audio_duration(plans: Sequence[EffectPlan]) -> float | None:
    """Return the last audio duration expected by any stage."""
    return next(
        (
            plan.qc_profile.expected_audio_duration
            for plan in reversed(plans)
            if plan.qc_profile.expected_audio_duration is not None
        ),
        None,
    )


def _last_audio_streams(plans: Sequence[EffectPlan]) -> int | None:
    """Return the last exact audio stream count declared by any stage."""
    return next(
        (
            plan.qc_profile.expected_audio_streams
            for plan in reversed(plans)
            if plan.qc_profile.expected_audio_streams is not None
        ),
        None,
    )


def _last_audio_sample_rate(plans: Sequence[EffectPlan]) -> int | None:
    """Return the last expected audio sample rate declared by any stage."""
    return next(
        (
            plan.qc_profile.expected_audio_sample_rate
            for plan in reversed(plans)
            if plan.qc_profile.expected_audio_sample_rate is not None
        ),
        None,
    )


def _last_audio_channels(plans: Sequence[EffectPlan]) -> int | None:
    """Return the last expected audio channel count declared by any stage."""
    return next(
        (
            plan.qc_profile.expected_audio_channels
            for plan in reversed(plans)
            if plan.qc_profile.expected_audio_channels is not None
        ),
        None,
    )


def _last_audio_channel_layout(plans: Sequence[EffectPlan]) -> str | None:
    """Return the last expected channel layout declared by any stage."""
    return next(
        (
            plan.qc_profile.expected_audio_channel_layout
            for plan in reversed(plans)
            if plan.qc_profile.expected_audio_channel_layout is not None
        ),
        None,
    )


def _source_start(plans: Sequence[EffectPlan]) -> float:
    """Return the input-seek offset declared by the first input trim."""
    return next(
        (plan.qc_profile.source_start for plan in plans if plan.qc_profile.source_start > 0),
        0.0,
    )


def _frame_count_tolerance(plans: Sequence[EffectPlan]) -> int:
    """Widen the frame count check when an input seek shifts frame boundaries."""
    declared = max((plan.qc_profile.frame_count_tolerance for plan in plans), default=0)
    if _source_start(plans) > 0:
        return max(1, declared)
    return declared
