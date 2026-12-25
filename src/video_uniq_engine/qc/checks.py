"""Deterministic quality-control checks for a rendered file."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc.color import color_contract_checks
from video_uniq_engine.qc.expectations import (
    declared_duration,
    expected_audio_streams,
    expected_geometry,
    mapping_segments,
)
from video_uniq_engine.qc.metric_checks import metric_checks
from video_uniq_engine.qc.report import check as _check
from video_uniq_engine.qc.timeline import timeline_checks
from video_uniq_engine.qc.timeline_frames import output_rate
from video_uniq_engine.qc.uniform import uniform_frame_check
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import QcCheck, QcReport, Segment
from video_uniq_engine.utils import ffmpeg

__all__ = ["run_qc"]

_DURATION_TOLERANCE = 0.15
_AV_TOLERANCE = 0.20
_FPS_TOLERANCE = 0.05


def _advisory(name: str, ok: bool, details: str) -> QcCheck:
    """Build a timeline check whose mismatch is reported but never blocks."""
    return QcCheck(name=name, status="pass" if ok else "warn", details=details)


def run_qc(
    *,
    source: MediaInfo,
    output: MediaInfo,
    segments: Sequence[Segment] | None,
    expected_duration: float,
    input_sha256: str,
    output_sha256: str,
    qc_profile: QcProfile | None = None,
    actual_frame_count: int | None = None,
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
        actual_frame_count: Independent decoded frame count, when the caller
            already measured it; otherwise it is measured here.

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
        actual_frame_count,
    )
    uniform, suspicious = _uniform_check(source, output, mapping, qc_profile)
    checks.append(uniform)
    return QcReport(
        passed=all(check.status != "fail" for check in checks),
        checks=tuple(checks),
        suspicious_timestamps=suspicious,
        profile=qc_profile,
    )


def _uniform_check(
    source: MediaInfo,
    output: MediaInfo,
    mapping: Sequence[Segment],
    qc_profile: QcProfile | None,
) -> tuple[QcCheck, tuple[float, ...]]:
    """Build the uniform-frame check with the optional timeline evidence."""
    return uniform_frame_check(
        source,
        output,
        mapping,
        () if qc_profile is None else qc_profile.intentional_solid_windows,
        ignore_gray=qc_profile is not None and qc_profile.color_adjusted,
        frame_timelines=() if qc_profile is None else qc_profile.frame_timelines,
        source_start=0.0 if qc_profile is None else qc_profile.source_start,
    )


def _basic_checks(
    source: MediaInfo,
    output: MediaInfo,
    segments: Sequence[Segment],
    expected_duration: float,
    input_sha256: str,
    output_sha256: str,
    qc_profile: QcProfile | None,
    actual_frame_count: int | None,
) -> list[QcCheck]:
    """Build the stream, geometry, timing and decode checks."""
    audio = expected_audio_streams(source, qc_profile)
    width, height = expected_geometry(source, qc_profile)
    checks: list[QcCheck] = [
        _check(
            "video_stream",
            output.video_streams == 1,
            f"expected one video stream, found {output.video_streams}",
        ),
        _check(
            "audio_stream",
            output.audio_streams == audio,
            f"expected {audio} audio stream(s), found {output.audio_streams}",
        ),
        _check(
            "frame_size",
            output.display_width == width and output.display_height == height,
            f"expected {width}x{height}, output {output.display_width}x{output.display_height}",
        ),
        _frame_rate_check(source, output, segments, qc_profile),
        _duration_check(output, expected_duration, qc_profile),
        _av_duration_check(output),
        _decode_check("video_decode", output.path, "0:v:0"),
    ]
    checks.extend(_audio_property_checks(output, qc_profile))
    checks.extend(timeline_checks(output, qc_profile, actual_frame_count))
    checks.extend(_audio_checks(output, input_sha256, output_sha256))
    if qc_profile is not None and qc_profile.output_color is not None:
        checks.extend(color_contract_checks(output, qc_profile.output_color))
    profile = qc_profile if qc_profile is not None else QcProfile()
    checks.extend(metric_checks(source, output, profile, segments))
    return checks


def _audio_property_checks(
    output: MediaInfo,
    qc_profile: QcProfile | None,
) -> list[QcCheck]:
    """Check declared sample rate, channels and layout of the first stream."""
    if qc_profile is None or not output.has_audio:
        return []
    declared = (
        ("audio_sample_rate", qc_profile.expected_audio_sample_rate, output.audio_sample_rate),
        ("audio_channels", qc_profile.expected_audio_channels, output.audio_channels),
        (
            "audio_channel_layout",
            qc_profile.expected_audio_channel_layout,
            output.audio_channel_layout,
        ),
    )
    return [
        _check(name, actual == expected, f"expected {expected}, output {actual}")
        for name, expected, actual in declared
        if expected is not None
    ]


def _audio_checks(
    output: MediaInfo,
    input_sha256: str,
    output_sha256: str,
) -> list[QcCheck]:
    """Build the audio decode and output digest checks."""
    if output.has_audio:
        checks = [_decode_check("audio_decode", output.path, "0:a:0")]
    else:
        checks = [QcCheck(name="audio_decode", status="warn", details="no audio stream to decode")]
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


def _frame_rate_check(
    source: MediaInfo,
    output: MediaInfo,
    segments: Sequence[Segment],
    qc_profile: QcProfile | None = None,
) -> QcCheck:
    """Check the effective output rate against the rate planned by the effect.

    A timeline profile declares its exact expected rate, checked first because
    a speed-scaled stream no longer follows the source rate. Without an
    explicit rate, the last frame map still names the rate its stage plans to
    produce. Segment speed scales timestamp spacing, so a valid VFR concat
    keeps its rate between ``source_fps * min_speed`` and
    ``source_fps * max_speed``. A five percent band around the planned range
    still reports real resampling such as 30 -> 25 fps. The nominal rate is
    checked first, but FFmpeg 8 guesses ``r_frame_rate`` as 1000000 fps for VFR
    output without audio, so the measured average replaces a value that cannot
    belong here.

    The rate describes the planned timeline, not the integrity of the file, so
    a mismatch is a warning and never fails the report.
    """
    planned_rate = None if qc_profile is None else output_rate(qc_profile)
    if planned_rate is not None:
        return _planned_frame_rate_check(output, planned_rate)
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
    return _advisory(
        "frame_rate",
        planned,
        f"planned {slowest:.6f}..{fastest:.6f} fps, output {rate:.6f} fps "
        f"(nominal {output.nominal_fps:.6f}, average {output.fps:.6f}), "
        f"tolerance {tolerance:.6f}",
    )


def _planned_frame_rate_check(output: MediaInfo, expected: float) -> QcCheck:
    """Report a timeline-planned rate against nominal or average output rate."""
    tolerance = max(0.5, expected * _FPS_TOLERANCE)
    # A VFR stream has no single rate: the nominal value is the stable
    # short-clip rate, while the average describes a segment concat. Either
    # one inside the planned band passes. The count below reports a real drop
    # or duplicate without turning the plan mismatch into a QC failure.
    nominal = output.nominal_fps
    average = output.fps
    within = abs(nominal - expected) <= tolerance or abs(average - expected) <= tolerance
    return _advisory(
        "frame_rate",
        within,
        f"expected {expected:.6f} fps, output nominal {nominal:.6f} fps, "
        f"average {average:.6f} fps, tolerance {tolerance:.6f}",
    )


def _duration_check(
    output: MediaInfo,
    expected_duration: float,
    qc_profile: QcProfile | None = None,
) -> QcCheck:
    """Report an output length that differs from the declared or plan contract.

    Effects such as ``speed``, ``segment_speed`` and ``time_trim`` change the
    length by design; a mismatch therefore stays informational and never
    fails the report.
    """
    declared = declared_duration(qc_profile)
    expected = expected_duration if declared is None else declared
    origin = "plan" if declared is None else "expect"
    tolerance = max(_DURATION_TOLERANCE, 2.0 / output.fps)
    delta = abs(output.duration - expected)
    return _advisory(
        "duration",
        delta <= tolerance,
        f"expected {expected:.3f}s ({origin}), output {output.duration:.3f}s, "
        f"delta {delta:.3f}s, tolerance {tolerance:.3f}s",
    )


def _av_duration_check(output: MediaInfo) -> QcCheck:
    """Report how far the audio and video streams end from each other.

    A length change by a timeline effect moves one end of the pair; the
    distance stays informational for the same reason as ``duration``.
    """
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
    return _advisory(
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
