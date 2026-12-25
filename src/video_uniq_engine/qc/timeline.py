"""Frame-count and audio-duration checks of a timeline effect plan.

Both checks describe the planned timeline rather than the integrity of the
file. A timeline-changing effect may legitimately shift the count or the audio
length, so a mismatch is a warning, not a QC failure.
"""

from __future__ import annotations

import math
from typing import Literal

from video_uniq_engine.exceptions import EngineError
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
    """Compare the decoded frame count with the plan without blocking QC.

    A timeline effect declares a tolerance for the frames its plan may shift;
    beyond that tolerance the difference is still informational. Without a
    declared tolerance the exact count stays an integrity expectation, because
    no effect announced a count change.
    """
    try:
        actual = (
            actual_frame_count
            if actual_frame_count is not None
            else count_video_frames(output.path)
        )
    except EngineError as error:
        return QcCheck(
            name="frame_count",
            status="warn",
            details=f"frame count is unavailable: {error.message}",
        )
    delta = abs(actual - expected)
    details = f"expected {expected} frames, decoded {actual}, delta {delta}, tolerance {tolerance}"
    if delta <= tolerance:
        return QcCheck(name="frame_count", status="pass", details=details)
    status: Literal["warn", "fail"] = "warn" if tolerance > 0 else "fail"
    return QcCheck(name="frame_count", status=status, details=details)


def _audio_duration_check(output: MediaInfo, expected: float) -> QcCheck:
    """Report a decoded audio length that differs from the planned sync point."""
    if output.audio_duration is None:
        return QcCheck(
            name="audio_duration",
            status="warn",
            details="audio duration is not reported reliably",
        )
    tolerance = max(_AV_TOLERANCE, 2.0 / output.fps)
    delta = abs(output.audio_duration - expected)
    details = (
        f"expected {expected:.3f}s, audio {output.audio_duration:.3f}s, "
        f"delta {delta:.3f}s, tolerance {tolerance:.3f}s"
    )
    status: Literal["pass", "warn"] = "pass" if delta <= tolerance else "warn"
    return QcCheck(name="audio_duration", status=status, details=details)
