"""Deterministic quality-control checks for a rendered file."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import frames
from video_uniq_engine.qc.expectations import expected_audio, expected_geometry, mapping_segments
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile, SolidWindow
from video_uniq_engine.schemas.result.models import QcCheck, QcReport, Segment
from video_uniq_engine.utils import ffmpeg

__all__ = ["run_qc"]

_DURATION_TOLERANCE = 0.15
_AV_TOLERANCE = 0.20
_MIN_UNIFORM_FRAME_SIZE = 8


def run_qc(
    *,
    source: MediaInfo,
    output: MediaInfo,
    segments: Sequence[Segment] | None,
    expected_duration: float,
    input_sha256: str,
    output_sha256: str,
    qc_profile: QcProfile | None = None,
) -> QcReport:
    """Run every deterministic QC check on the rendered output.

    Args:
        source: Probe of the input file.
        output: Probe of the rendered temporary file.
        segments: Segment map used to compare sampled source positions.
        expected_duration: Duration implied by the segment speeds, in seconds.
        input_sha256: SHA-256 of the input file.
        output_sha256: SHA-256 of the rendered file.
        qc_profile: Effect-declared timing, geometry and audio expectations.
            ``None`` keeps the original segment-speed behavior.

    Returns:
        A report whose ``passed`` flag is false only when a check fails.
    """
    mapping = mapping_segments(source, segments, qc_profile)
    checks = _basic_checks(
        source,
        output,
        mapping,
        expected_duration,
        input_sha256,
        output_sha256,
        qc_profile,
    )
    uniform, suspicious = _uniform_frame_check(
        source,
        output,
        mapping,
        () if qc_profile is None else qc_profile.intentional_solid_windows,
    )
    checks.append(uniform)
    return QcReport(
        passed=all(check.status != "fail" for check in checks),
        checks=tuple(checks),
        suspicious_timestamps=suspicious,
    )


def _basic_checks(
    source: MediaInfo,
    output: MediaInfo,
    segments: Sequence[Segment],
    expected_duration: float,
    input_sha256: str,
    output_sha256: str,
    qc_profile: QcProfile | None,
) -> list[QcCheck]:
    """Build the stream, geometry, timing and decode checks."""
    audio = expected_audio(source, qc_profile)
    width, height = expected_geometry(source, qc_profile)
    checks: list[QcCheck] = [
        _check(
            "video_stream",
            output.video_streams == 1,
            f"expected one video stream, found {output.video_streams}",
        ),
        _check(
            "audio_stream",
            output.has_audio == audio,
            f"expected audio={audio}, output audio={output.has_audio}",
        ),
        _check(
            "frame_size",
            output.width == width and output.height == height,
            f"expected {width}x{height}, output {output.width}x{output.height}",
        ),
        _frame_rate_check(source, output, segments),
        _duration_check(output, expected_duration),
        _av_duration_check(output),
        _decode_check("video_decode", output.path, "0:v:0"),
    ]
    if output.has_audio:
        checks.append(_decode_check("audio_decode", output.path, "0:a:0"))
    else:
        checks.append(
            QcCheck(name="audio_decode", status="warn", details="no audio stream to decode")
        )
    checks.append(
        _check(
            "output_hash",
            output_sha256 != input_sha256,
            "output digest differs from the input"
            if output_sha256 != input_sha256
            else "output digest equals the input digest",
        )
    )
    return checks


def _check(name: str, ok: bool, details: str) -> QcCheck:
    """Build a pass/fail check from a boolean condition."""
    return QcCheck(name=name, status="pass" if ok else "fail", details=details)


def _frame_rate_check(
    source: MediaInfo,
    output: MediaInfo,
    segments: Sequence[Segment],
) -> QcCheck:
    """Check the effective output rate against the rate planned by the effect.

    Segment speed scales timestamp spacing, so a valid VFR concat keeps its
    rate between ``source_fps * min_speed`` and ``source_fps * max_speed``.
    A five percent band around the planned range still rejects real
    resampling such as 30 -> 25 fps. The nominal rate is checked first, but
    FFmpeg 8 guesses ``r_frame_rate`` as 1000000 fps for VFR output without
    audio, so the measured average replaces a value that cannot belong here.
    """
    speeds = [segment.speed for segment in segments]
    if not speeds:
        return QcCheck(
            name="frame_rate",
            status="warn",
            details="no segment map to derive the planned frame rate",
        )
    source_rate = source.nominal_fps
    slowest = source_rate * min(speeds)
    fastest = source_rate * max(speeds)
    tolerance = max(0.01, fastest * 0.05)
    # The average is too noisy for very short clips to be the default.
    rate = output.fps if output.nominal_fps > fastest * 4.0 else output.nominal_fps
    planned = slowest - tolerance <= rate <= fastest + tolerance
    return _check(
        "frame_rate",
        planned,
        f"planned {slowest:.6f}..{fastest:.6f} fps, output {rate:.6f} fps "
        f"(nominal {output.nominal_fps:.6f}, average {output.fps:.6f}), "
        f"tolerance {tolerance:.6f}",
    )


def _duration_check(output: MediaInfo, expected_duration: float) -> QcCheck:
    """Compare the output duration with the duration implied by segments."""
    tolerance = max(_DURATION_TOLERANCE, 2.0 / output.fps)
    delta = abs(output.duration - expected_duration)
    return _check(
        "duration",
        delta <= tolerance,
        f"expected {expected_duration:.3f}s, output {output.duration:.3f}s, "
        f"delta {delta:.3f}s, tolerance {tolerance:.3f}s",
    )


def _av_duration_check(output: MediaInfo) -> QcCheck:
    """Check that audio and video streams end within the allowed distance."""
    if not output.has_audio:
        return QcCheck(name="av_duration", status="warn", details="no audio stream to compare")
    if output.video_duration is None or output.audio_duration is None:
        return QcCheck(
            name="av_duration",
            status="warn",
            details="stream durations are not reported reliably",
        )
    tolerance = max(_AV_TOLERANCE, 2.0 / output.fps)
    delta = abs(output.video_duration - output.audio_duration)
    return _check(
        "av_duration",
        delta <= tolerance,
        f"video {output.video_duration:.3f}s, audio {output.audio_duration:.3f}s, "
        f"delta {delta:.3f}s, tolerance {tolerance:.3f}s",
    )


def _decode_check(name: str, path: Path, selector: str) -> QcCheck:
    """Decode one output stream to the end and report the FFmpeg outcome."""
    try:
        ffmpeg.run_ffmpeg(["-v", "error", "-i", str(path), "-map", selector, "-f", "null", "-"])
    except EngineError as exc:
        return QcCheck(name=name, status="fail", details=f"decode failed: {exc.message}")
    return QcCheck(name=name, status="pass", details=f"stream {selector} decoded to the end")


def _uniform_warn(details: str) -> tuple[QcCheck, tuple[float, ...]]:
    """Return a non-failing uniform-frames result with its reason."""
    return QcCheck(name="uniform_frames", status="warn", details=details), ()


def _uniform_frame_check(
    source: MediaInfo,
    output: MediaInfo,
    segments: Sequence[Segment],
    windows: Sequence[SolidWindow] = (),
) -> tuple[QcCheck, tuple[float, ...]]:
    """Detect new runs of solid-color frames that the source did not have."""
    if not segments:
        return _uniform_warn("no timeline mapping for frame comparison")
    if min(output.width, output.height) < _MIN_UNIFORM_FRAME_SIZE:
        return _uniform_warn(
            f"{output.width}x{output.height} output is too small for a solid-color comparison"
        )
    try:
        source_frames = frames.sample_frames(source.path)
        output_frames = frames.sample_frames(output.path)
    except EngineError as exc:
        return _uniform_warn(f"frame sampling unavailable: {exc.message}")
    if source_frames.shape[0] == 0 or output_frames.shape[0] == 0:
        return _uniform_warn("frame sampling returned no frames")
    source_categories = frames.classify_frames(source_frames)
    output_categories = frames.classify_frames(output_frames)
    new_flags, unknown = _new_defect_flags(output_categories, source_categories, segments)
    runs = frames.find_suspicious_runs(
        frames.mask_intentional_windows(new_flags, windows, output.fps)
    )
    timestamps = tuple(round(index / frames.SAMPLE_FPS, 3) for index in runs)
    return _uniform_result(
        timestamps=timestamps,
        unknown=unknown,
        sampled=output_frames.shape[0],
    )


def _new_defect_flags(
    output_categories: Sequence[frozenset[str]],
    source_categories: Sequence[frozenset[str]],
    segments: Sequence[Segment],
) -> tuple[list[bool], int]:
    """Compare each sampled output frame with its mapped source frame."""
    new_flags: list[bool] = []
    unknown = 0
    for index, categories in enumerate(output_categories):
        source_time = frames.map_output_time_to_source(index / frames.SAMPLE_FPS, segments)
        source_index = int(round(source_time * frames.SAMPLE_FPS))
        if source_index < 0 or source_index >= len(source_categories):
            unknown += 1
            new_flags.append(False)
            continue
        new_flags.append(bool(categories - source_categories[source_index]))
    return new_flags, unknown


def _uniform_result(
    *,
    timestamps: tuple[float, ...],
    unknown: int,
    sampled: int,
) -> tuple[QcCheck, tuple[float, ...]]:
    """Turn comparison evidence into a fail, warn or pass result."""
    if timestamps:
        return (
            QcCheck(
                name="uniform_frames",
                status="fail",
                details=f"new solid-color scenes at {list(timestamps)}",
            ),
            timestamps,
        )
    if unknown:
        return (
            QcCheck(
                name="uniform_frames",
                status="warn",
                details=f"{unknown} sampled frames had no reliable source match",
            ),
            (),
        )
    return (
        QcCheck(
            name="uniform_frames",
            status="pass",
            details=f"no new solid-color scenes in {sampled} sampled frames",
        ),
        (),
    )
