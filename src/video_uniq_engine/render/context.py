"""Mutable run state and result-document construction."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from video_uniq_engine import __version__
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.job.models import Job
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.result.models import (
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

    job_path: Path
    result_path: Path
    started: float
    job: Job | None = None
    source: MediaInfo | None = None
    segments: list[Segment] = field(default_factory=list)
    filter_complex: str | None = None
    expected_duration: float | None = None
    input_sha256: str | None = None
    output_sha256: str | None = None
    duration_after: float | None = None
    qc: QcReport | None = None
    ffmpeg_version: str | None = None
    probe_ms: int = 0
    render_ms: int = 0
    qc_ms: int = 0
    total_ms: int = 0
    output_published: bool = False


def completed_result(context: _RunContext) -> RenderResult:
    """Build a completed result from a fully successful context."""
    job = context.job
    source = context.source
    assert job is not None and source is not None
    assert context.output_sha256 is not None and context.qc is not None
    assert context.filter_complex is not None and context.expected_duration is not None
    return RenderResult(
        status="completed",
        engine_version=__version__,
        ffmpeg_version=context.ffmpeg_version,
        seed=job.seed,
        input_sha256=context.input_sha256,
        output_sha256=context.output_sha256,
        duration_before=source.duration,
        duration_after=context.duration_after,
        expected_duration=context.expected_duration,
        segments=tuple(context.segments),
        filter_complex=context.filter_complex,
        params=job.recipe.effects[0].params,
        qc=context.qc,
        timings_ms=timings(context),
    )


def failed_result(context: _RunContext, error: EngineError) -> RenderResult:
    """Build a failed result from whatever the run managed to collect."""
    job = context.job
    params = job.recipe.effects[0].params if job is not None else None
    return RenderResult(
        status="failed",
        engine_version=__version__,
        ffmpeg_version=context.ffmpeg_version,
        seed=job.seed if job is not None else None,
        input_sha256=context.input_sha256,
        output_sha256=context.output_sha256,
        duration_before=context.source.duration if context.source is not None else None,
        duration_after=context.duration_after,
        expected_duration=context.expected_duration,
        segments=tuple(context.segments),
        filter_complex=context.filter_complex,
        params=params,
        qc=context.qc,
        timings_ms=timings(context),
        error=ErrorInfo(code=error.code, message=error.message),
    )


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
