"""Render orchestration: prepare, one FFmpeg pass, QC and result publication."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.effects.segment_speed import build_filter
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc.checks import run_qc
from video_uniq_engine.render.context import (
    _RunContext,
    completed_result,
    elapsed_ms,
    failed_result,
)
from video_uniq_engine.render.ffmpeg_cmd import run_render_ffmpeg
from video_uniq_engine.render.publish import (
    create_temp,
    publish_exclusive,
    sha256_file,
    write_result,
)
from video_uniq_engine.render.validate import load_job, validate_paths, validate_source
from video_uniq_engine.schemas.result.models import QcReport
from video_uniq_engine.utils.ffmpeg import (
    ffmpeg_version,
    probe_media,
    setpts_strip_fps_supported,
)

__all__ = ["run_render"]

_EXIT_OK = 0
_EXIT_FAILURE = 1


def run_render(job_path: Path, result_path: Path) -> int:
    """Run one render job and return the process exit code.

    Args:
        job_path: JSON job document.
        result_path: Destination of the result JSON, which must not exist.

    Returns:
        ``0`` only when the output was published and QC passed, ``1`` otherwise.
    """
    context = _RunContext(
        job_path=job_path,
        result_path=result_path,
        started=time.perf_counter(),
    )
    try:
        _prepare(context)
        _render(context)
        _finish(context)
    except EngineError as exc:
        _discard_published_output(context)
        _write_failure(context, exc)
        return _EXIT_FAILURE
    except Exception as exc:  # noqa: BLE001 - the CLI must fail closed, never return success
        _diagnose(f"unexpected render failure: {type(exc).__name__}: {exc}")
        _discard_published_output(context)
        _write_failure(context, EngineError("internal_error", f"{type(exc).__name__}: {exc}"))
        return _EXIT_FAILURE
    return _EXIT_OK


def _prepare(context: _RunContext) -> None:
    """Load the job, validate every path and probe the source before FFmpeg."""
    job = load_job(context.job_path)
    context.job = job
    validate_paths(job, context.result_path)
    context.ffmpeg_version = ffmpeg_version()
    probe_started = time.perf_counter()
    context.source = probe_media(job.input)
    context.probe_ms = elapsed_ms(probe_started)
    validate_source(context.source)


def _render(context: _RunContext) -> None:
    """Plan the effect, build the graph and render one temporary file."""
    job = context.job
    source = context.source
    assert job is not None and source is not None
    effect = job.recipe.effects[0]
    builder = EFFECT_REGISTRY.get(effect.name)
    if builder is None:
        raise EngineError("unknown_effect", f"unknown effect: {effect.name}")
    context.segments = builder(source.timeline_duration, source.fps, effect.params, job.seed)
    version = context.ffmpeg_version
    assert version is not None
    context.filter_complex = build_filter(
        context.segments,
        source.has_audio,
        strip_fps=setpts_strip_fps_supported(version),
    )
    context.expected_duration = sum(
        (segment.end - segment.start) / segment.speed for segment in context.segments
    )
    context.input_sha256 = sha256_file(job.input)

    temporary = create_temp(job.output)
    try:
        render_started = time.perf_counter()
        try:
            run_render_ffmpeg(job, temporary, context.filter_complex, source.has_audio)
        finally:
            context.render_ms = elapsed_ms(render_started)
        _run_qc_stage(context, temporary)
    finally:
        temporary.unlink(missing_ok=True)


def _run_qc_stage(context: _RunContext, temporary: Path) -> None:
    """Probe and QC the temporary output, publishing it only when QC passes."""
    job = context.job
    source = context.source
    expected = context.expected_duration
    input_sha256 = context.input_sha256
    assert job is not None and source is not None
    assert expected is not None and input_sha256 is not None
    qc_started = time.perf_counter()
    rendered = probe_media(temporary)
    rendered_sha256 = sha256_file(temporary)
    report: QcReport = run_qc(
        source=source,
        output=rendered,
        segments=context.segments,
        expected_duration=expected,
        input_sha256=input_sha256,
        output_sha256=rendered_sha256,
    )
    context.qc = report
    context.duration_after = rendered.duration
    context.qc_ms = elapsed_ms(qc_started)
    if not report.passed:
        failed = ", ".join(check.name for check in report.checks if check.status == "fail")
        raise EngineError("qc_failed", f"quality control failed: {failed}")
    publish_exclusive(
        temporary,
        job.output,
        exists_code="output_exists",
        failure_code="output_write_failed",
    )
    context.output_sha256 = rendered_sha256
    context.output_published = True


def _finish(context: _RunContext) -> None:
    """Measure the run and write a completed result document."""
    context.total_ms = elapsed_ms(context.started)
    write_result(context.result_path, completed_result(context))


def _write_failure(context: _RunContext, error: EngineError) -> None:
    """Write a failure result; never replace a result file that already exists."""
    context.total_ms = elapsed_ms(context.started)
    _diagnose(f"{error.code}: {error.message}")
    try:
        write_result(context.result_path, failed_result(context, error))
    except EngineError as write_error:
        _diagnose(f"could not write result: {write_error.message}")


def _discard_published_output(context: _RunContext) -> None:
    """Remove an output published earlier when a later stage fails."""
    if not context.output_published or context.job is None:
        return
    try:
        context.job.output.unlink(missing_ok=True)
    except OSError as exc:
        _diagnose(f"could not remove published output: {exc}")
    context.output_published = False


def _diagnose(message: str) -> None:
    """Write one diagnostic line to standard error without a logging dependency."""
    sys.stderr.write(f"video-uniq-engine: {message}\n")
