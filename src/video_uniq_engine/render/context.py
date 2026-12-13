"""Mutable run state and version 2 result-document construction."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from video_uniq_engine import __version__
from video_uniq_engine.exceptions import EngineError, is_retryable
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.schemas.job.models import Job, RenderRequest
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import (
    AppliedEffect,
    ErrorInfo,
    QcReport,
    RenderResult,
    Segment,
    TimingsMs,
)

__all__ = ["completed_result", "elapsed_ms", "failed_result", "timings"]


@dataclass
class _RunContext:
    """Mutable state of one render run, used to build a success or failure result."""

    result_path: Path
    started: float
    request: RenderRequest | None = None
    job: Job | None = None
    profile: Profile | None = None
    profile_id: str | None = None
    copy_index: int | None = None
    attempt: int | None = None
    recipe_version: str | None = None
    seed: int | None = None
    source: MediaInfo | None = None
    segments: tuple[Segment, ...] | None = None
    filter_complex: str | None = None
    expected_duration: float | None = None
    source_start: float | None = None
    source_duration: float | None = None
    expected_frame_count: int | None = None
    expected_fps: float | None = None
    expected_audio_duration: float | None = None
    expected_audio_streams: int | None = None
    expected_audio_sample_rate: int | None = None
    expected_audio_channels: int | None = None
    expected_audio_channel_layout: str | None = None
    actual_frame_count: int | None = None
    actual_fps: float | None = None
    actual_audio_duration: float | None = None
    actual_audio_sample_rate: int | None = None
    actual_audio_channels: int | None = None
    actual_audio_channel_layout: str | None = None
    frame_map: tuple[int, ...] | None = None
    time_map_digest: str | None = None
    source_sha256: str | None = None
    output_sha256: str | None = None
    duration_after: float | None = None
    qc: QcReport | None = None
    qc_profile: QcProfile | None = None
    ffmpeg_version: str | None = None
    probe_ms: int = 0
    render_ms: int = 0
    qc_ms: int = 0
    total_ms: int = 0
    output_published: bool = False
    applied_effects: tuple[AppliedEffect, ...] = ()


def completed_result(context: _RunContext) -> RenderResult:
    """Build a completed v2 result from a fully successful context."""
    source = context.source
    assert source is not None and context.qc is not None
    assert context.profile_id is not None and context.recipe_version is not None
    assert context.copy_index is not None and context.attempt is not None
    assert context.seed is not None and context.source_sha256 is not None
    assert context.output_sha256 is not None
    assert context.filter_complex is not None and context.expected_duration is not None
    effects = _effect_entries(context, error_code=None)
    assert effects
    return RenderResult(
        status="completed",
        engine_version=__version__,
        ffmpeg_version=context.ffmpeg_version,
        profile=context.profile_id,
        recipe_version=context.recipe_version,
        copy_index=context.copy_index,
        attempt=context.attempt,
        seed=context.seed,
        source_sha256=context.source_sha256,
        output_sha256=context.output_sha256,
        duration_before=source.duration,
        duration_after=context.duration_after,
        expected_duration=context.expected_duration,
        source_start=context.source_start,
        source_duration=context.source_duration,
        expected_frame_count=context.expected_frame_count,
        expected_fps=context.expected_fps,
        expected_audio_duration=context.expected_audio_duration,
        expected_audio_streams=context.expected_audio_streams,
        expected_audio_sample_rate=context.expected_audio_sample_rate,
        expected_audio_channels=context.expected_audio_channels,
        expected_audio_channel_layout=context.expected_audio_channel_layout,
        actual_frame_count=context.actual_frame_count,
        actual_fps=context.actual_fps,
        actual_audio_duration=context.actual_audio_duration,
        actual_audio_sample_rate=context.actual_audio_sample_rate,
        actual_audio_channels=context.actual_audio_channels,
        actual_audio_channel_layout=context.actual_audio_channel_layout,
        frame_map=context.frame_map,
        time_map_digest=context.time_map_digest,
        segments=context.segments,
        filter_complex=context.filter_complex,
        params=effects[0].params,
        effects=effects,
        qc=context.qc,
        timings_ms=timings(context),
    )


def failed_result(context: _RunContext, error: EngineError) -> RenderResult:
    """Build a failed v2 result from whatever the run managed to collect."""
    effects = _effect_entries(context, error_code=error.code)
    return RenderResult(
        status="failed",
        engine_version=__version__,
        ffmpeg_version=context.ffmpeg_version,
        profile=context.profile_id,
        recipe_version=context.recipe_version,
        copy_index=context.copy_index,
        attempt=context.attempt,
        seed=context.seed,
        source_sha256=context.source_sha256,
        output_sha256=context.output_sha256,
        duration_before=context.source.duration if context.source is not None else None,
        duration_after=context.duration_after,
        expected_duration=context.expected_duration,
        source_start=context.source_start,
        source_duration=context.source_duration,
        expected_frame_count=context.expected_frame_count,
        expected_fps=context.expected_fps,
        expected_audio_duration=context.expected_audio_duration,
        expected_audio_streams=context.expected_audio_streams,
        expected_audio_sample_rate=context.expected_audio_sample_rate,
        expected_audio_channels=context.expected_audio_channels,
        expected_audio_channel_layout=context.expected_audio_channel_layout,
        actual_frame_count=context.actual_frame_count,
        actual_fps=context.actual_fps,
        actual_audio_duration=context.actual_audio_duration,
        actual_audio_sample_rate=context.actual_audio_sample_rate,
        actual_audio_channels=context.actual_audio_channels,
        actual_audio_channel_layout=context.actual_audio_channel_layout,
        frame_map=context.frame_map,
        time_map_digest=context.time_map_digest,
        segments=context.segments,
        filter_complex=context.filter_complex,
        params=effects[0].params if effects else None,
        effects=effects,
        qc=context.qc,
        timings_ms=timings(context),
        error=ErrorInfo(
            code=error.code,
            message=error.message,
            retryable=is_retryable(error.code),
        ),
    )


def _effect_entries(
    context: _RunContext,
    *,
    error_code: str | None,
) -> tuple[AppliedEffect, ...]:
    """List profile effects, marking unplanned ones with an explicit reason."""
    if context.profile is None:
        return context.applied_effects
    planned = {effect.name: effect for effect in context.applied_effects}
    reason = error_code or "not_applied"
    entries: list[AppliedEffect] = []
    for effect in context.profile.effects:
        entry = planned.get(effect.name)
        if entry is not None:
            entries.append(entry)
            continue
        entries.append(
            AppliedEffect(
                name=effect.name,
                params=effect.params,
                applied=False,
                reason=reason,
            )
        )
    return tuple(entries)


def timings(context: _RunContext) -> TimingsMs:
    """Return the immutable stage timings of the run."""
    return TimingsMs(
        probe=context.probe_ms,
        render=context.render_ms,
        qc=context.qc_ms,
        total=context.total_ms,
    )


def elapsed_ms(started: float) -> int:
    """Return non-negative elapsed milliseconds since ``started``."""
    return max(0, round((time.perf_counter() - started) * 1000))
