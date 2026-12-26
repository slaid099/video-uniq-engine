"""Mutable run state and version 2 result-document construction."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from video_uniq_engine import __version__
from video_uniq_engine.exceptions import EngineError, is_retryable
from video_uniq_engine.render.passport import (
    engine_commit,
    legacy_repeat_command,
    production_repeat_command,
)
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.schemas.job.models import Job, RenderRequest
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import DEFAULT_MAX_OUTPUT_BYTES, QcProfile
from video_uniq_engine.schemas.result.models import (
    AppliedEffect,
    ErrorInfo,
    ErrorStep,
    OverlayReport,
    QcReport,
    RenderResult,
    Segment,
    TimingsMs,
)

__all__ = [
    "completed_result",
    "effect_entries",
    "elapsed_ms",
    "failed_result",
    "overlay_report",
    "timings",
]


@dataclass
class _RunContext:
    """Mutable state of one render run, used to build a success or failure result."""

    result_path: Path
    started: float
    request: RenderRequest | None = None
    job: Job | None = None
    job_path: Path | None = None
    profile: Profile | None = None
    profile_id: str | None = None
    copy_index: int | None = None
    attempt: int | None = None
    recipe_version: str | None = None
    seed: int | None = None
    stage: str = "validate"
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
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES
    max_output_bytes_source: str = "default"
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
    overlay_pool: Any | None = None
    overlay_report: Any | None = None

    @property
    def input_path(self) -> Path | None:
        """Return the validated input path of either run mode."""
        if self.request is not None:
            return self.request.input
        if self.job is not None:
            return self.job.input
        return None

    @property
    def output_path(self) -> Path | None:
        """Return the validated output path of either run mode."""
        if self.request is not None:
            return self.request.output
        if self.job is not None:
            return self.job.output
        return None

    def repeat_command(self) -> str | None:
        """Return the replay command when the request or job was parsed."""
        if self.request is not None:
            request = self.request
            seed = self.seed if self.seed is not None else request.seed
            return production_repeat_command(
                input_path=str(request.input),
                output_path=str(request.output),
                profile=request.profile,
                copy_index=request.copy_index,
                attempt=request.attempt,
                result_path=str(request.result),
                seed=seed,
                overlay_manifest=(
                    str(request.overlay_manifest) if request.overlay_manifest is not None else None
                ),
                max_output_bytes=(
                    request.max_output_bytes
                    if request.max_output_bytes_source == "external"
                    else None
                ),
            )
        if self.job is not None and self.job_path is not None:
            return legacy_repeat_command(self.job_path, self.result_path)
        return None

    def annotate_error(self, error: EngineError) -> EngineError:
        """Attach the current pipeline stage to an unclassified engine failure."""
        if error.step != "internal":
            return error
        return EngineError(error.code, error.message, self.stage)


def _passport_fields(context: _RunContext) -> dict[str, Any]:
    """Return the passport fields shared by completed and failed results."""
    return {
        "engine_commit": engine_commit(),
        "input_path": str(context.input_path) if context.input_path is not None else None,
        "output_path": str(context.output_path) if context.output_path is not None else None,
        "repeat_command": context.repeat_command(),
    }


def overlay_report(effects: tuple[AppliedEffect, ...]) -> OverlayReport | None:
    """Record the manifest overlay outcome, including deterministic skips."""
    for effect in effects:
        if effect.name != "overlay":
            continue
        params = effect.params or {}
        if params.get("manifest_sha256") is None:
            return None
        decision = params.get("decision", "apply" if effect.applied else "skip")
        reason = effect.reason or params.get("reason") or params.get("skip_reason")
        return OverlayReport(
            manifest_sha256=str(params["manifest_sha256"]),
            decision="apply" if decision == "apply" else "skip",
            reason=None if decision == "apply" else str(reason or "skipped"),
            asset_id=params.get("asset_id"),
            asset_sha256=params.get("asset_sha256"),
            params=params,
        )
    return None


def completed_result(context: _RunContext) -> RenderResult:
    """Build a completed v2 result from a fully successful context."""
    source = context.source
    assert source is not None and context.qc is not None
    assert context.profile_id is not None and context.recipe_version is not None
    assert context.copy_index is not None and context.attempt is not None
    assert context.seed is not None and context.source_sha256 is not None
    assert context.output_sha256 is not None
    assert context.filter_complex is not None and context.expected_duration is not None
    effects = effect_entries(context, error_code=None)
    assert effects
    return RenderResult(
        status="completed",
        **_passport_fields(context),
        **_run_fields(context, effects),
    )


def failed_result(context: _RunContext, error: EngineError) -> RenderResult:
    """Build a failed v2 result from whatever the run managed to collect."""
    effects = effect_entries(context, error_code=error.code)
    return RenderResult(
        status="failed",
        **_passport_fields(context),
        **_run_fields(context, effects),
        error=ErrorInfo(
            code=error.code,
            message=error.message,
            retryable=is_retryable(error.code),
            step=cast(ErrorStep, error.step),
        ),
    )


def _run_fields(
    context: _RunContext,
    effects: tuple[AppliedEffect, ...],
) -> dict[str, Any]:
    """Return every render, QC and effect field of a v2 result."""
    fields: dict[str, Any] = {
        "engine_version": __version__,
        "ffmpeg_version": context.ffmpeg_version,
        "profile": context.profile_id,
        "recipe_version": context.recipe_version,
        "copy_index": context.copy_index,
        "attempt": context.attempt,
        "seed": context.seed,
        "source_sha256": context.source_sha256,
        "output_sha256": context.output_sha256,
        "duration_before": context.source.duration if context.source is not None else None,
        "duration_after": context.duration_after,
        "expected_duration": context.expected_duration,
        "source_start": context.source_start,
        "source_duration": context.source_duration,
        "expected_frame_count": context.expected_frame_count,
        "expected_fps": context.expected_fps,
        "expected_audio_duration": context.expected_audio_duration,
        "expected_audio_streams": context.expected_audio_streams,
        "expected_audio_sample_rate": context.expected_audio_sample_rate,
        "expected_audio_channels": context.expected_audio_channels,
        "expected_audio_channel_layout": context.expected_audio_channel_layout,
        "actual_frame_count": context.actual_frame_count,
        "actual_fps": context.actual_fps,
        "actual_audio_duration": context.actual_audio_duration,
        "actual_audio_sample_rate": context.actual_audio_sample_rate,
        "actual_audio_channels": context.actual_audio_channels,
        "actual_audio_channel_layout": context.actual_audio_channel_layout,
        "frame_map": context.frame_map,
        "time_map_digest": context.time_map_digest,
        "segments": context.segments,
        "filter_complex": context.filter_complex,
        "params": effects[0].params if effects else None,
        "effects": effects,
        "qc": context.qc,
        "timings_ms": timings(context),
    }
    if context.overlay_report is not None:
        fields["overlay"] = context.overlay_report
    return fields


def effect_entries(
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
