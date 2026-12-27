"""QC of a rendered temporary file and atomic output publication."""

from __future__ import annotations

import time
from pathlib import Path

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc.checks import run_qc
from video_uniq_engine.render.context import _RunContext, elapsed_ms
from video_uniq_engine.render.publish import publish_exclusive, sha256_file
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.result.models import QcReport
from video_uniq_engine.utils.ffmpeg import count_video_frames, probe_media

__all__ = ["run_qc_stage"]


def run_qc_stage(context: _RunContext, temporary: Path, output_path: Path) -> None:
    """Probe and QC the temporary output, publishing it only when QC passes."""
    source = context.source
    expected = context.expected_duration
    source_sha256 = context.source_sha256
    assert source is not None and expected is not None and source_sha256 is not None
    context.stage = "qc"
    qc_started = time.perf_counter()
    rendered = _probe_rendered(temporary)
    rendered_sha256 = sha256_file(temporary, step="qc")
    actual_frames = _count_frames(context, temporary)
    report = run_qc(
        source=source,
        output=rendered,
        segments=context.segments,
        expected_duration=expected,
        input_sha256=source_sha256,
        output_sha256=rendered_sha256,
        qc_profile=context.qc_profile,
        actual_frame_count=actual_frames,
        max_output_bytes=context.max_output_bytes,
        max_output_bytes_source=context.max_output_bytes_source,
    )
    context.qc = report
    context.duration_after = rendered.duration
    context.actual_frame_count = actual_frames
    context.actual_fps = rendered.fps
    context.actual_audio_duration = rendered.audio_duration
    context.actual_audio_sample_rate = rendered.audio_sample_rate
    context.actual_audio_channels = rendered.audio_channels
    context.actual_audio_channel_layout = rendered.audio_channel_layout
    context.qc_ms = elapsed_ms(qc_started)
    if not report.passed:
        _raise_size_failure(report)
        failed = ", ".join(check.name for check in report.checks if check.status == "fail")
        raise EngineError("qc_failed", f"quality control failed: {failed}", "qc")
    context.stage = "publish"
    publish_exclusive(
        temporary,
        output_path,
        exists_code="output_exists",
        failure_code="output_write_failed",
        step="publish",
    )
    context.output_sha256 = rendered_sha256
    context.output_published = True


def _raise_size_failure(report: QcReport) -> None:
    """Raise the dedicated output-size failure before the generic QC failure."""
    for check in report.checks:
        if check.name == "output_size" and check.status == "fail":
            raise EngineError(check.reason or "output_too_large", check.details, "qc")


def _count_frames(context: _RunContext, temporary: Path) -> int | None:
    """Count decoded frames when a profile declares an expected count.

    A failed count is not fatal here: ``run_qc`` repeats the measurement and
    turns a real failure into a QC error, while a mocked QC stage in unit tests
    can run without an FFprobe binary.
    """
    profile = context.qc_profile
    if profile is None or profile.expected_frame_count is None:
        return None
    try:
        return count_video_frames(temporary)
    except EngineError:
        return None


def _probe_rendered(temporary: Path) -> MediaInfo:
    """Probe the rendered file and classify an unreadable output as retryable."""
    try:
        return probe_media(temporary)
    except EngineError as exc:
        raise EngineError(
            "ffmpeg_failed",
            f"rendered output is not readable: {exc.message}",
            "qc",
        ) from exc
