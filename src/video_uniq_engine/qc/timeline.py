"""Frame-count and audio-duration checks of a timeline effect plan."""

from __future__ import annotations

import math

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc.report import check as _check
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import QcCheck
from video_uniq_engine.utils.ffmpeg import count_video_frames

__all__ = ["planned_duration_changed", "timeline_checks"]

_AV_TOLERANCE = 0.20


def planned_duration_changed(source: MediaInfo, profile: QcProfile) -> bool:
    """Return whether the plan shortens or lengthens the source timeline."""
    if profile.expected_duration is None:
        return False
    return not math.isclose(
        profile.expected_duration,
        source.timeline_duration,
        rel_tol=0.0,
        abs_tol=1e-6,
    )


def timeline_checks(
    output: MediaInfo,
    qc_profile: QcProfile | None,
    actual_frame_count: int | None,
) -> list[QcCheck]:
    """Build the frame-count and audio-duration checks of a timeline plan."""
    if qc_profile is None:
        return []
    checks: list[QcCheck] = []
    if qc_profile.expected_frame_count is not None:
        checks.append(
            _frame_count_check(
                output,
                qc_profile.expected_frame_count,
                qc_profile.frame_count_tolerance,
                actual_frame_count,
            )
        )
    if qc_profile.expected_audio_duration is not None and output.has_audio:
        checks.append(_audio_duration_check(output, qc_profile.expected_audio_duration))
    return checks


def _frame_count_check(
    output: MediaInfo,
    expected: int,
    tolerance: int,
    actual_frame_count: int | None,
) -> QcCheck:
    """Count decoded frames independently and compare them with the plan."""
    try:
        actual = (
            actual_frame_count
            if actual_frame_count is not None
            else count_video_frames(output.path)
        )
    except EngineError as error:
        return QcCheck(
            name="frame_count",
            status="fail",
            details=f"frame count is unavailable: {error.message}",
        )
    delta = abs(actual - expected)
    return _check(
        "frame_count",
        delta <= tolerance,
        f"expected {expected} frames, decoded {actual}, delta {delta}, tolerance {tolerance}",
    )


def _audio_duration_check(output: MediaInfo, expected: float) -> QcCheck:
    """Compare the decoded audio duration with the planned sync compensation."""
    if output.audio_duration is None:
        return QcCheck(
            name="audio_duration",
            status="warn",
            details="audio duration is not reported reliably",
        )
    tolerance = max(_AV_TOLERANCE, 2.0 / output.fps)
    delta = abs(output.audio_duration - expected)
    return _check(
        "audio_duration",
        delta <= tolerance,
        f"expected {expected:.3f}s, audio {output.audio_duration:.3f}s, "
        f"delta {delta:.3f}s, tolerance {tolerance:.3f}s",
    )
