"""Always-on integrity checks for picture, audio and temporal defects.

Every production render runs the full set: black/freeze/flicker/crop metrics
and audio levels. A measurement failure turns its own checks into explicit
failures while the remaining checks still produce records, so the report always
names every integrity check.
"""

from __future__ import annotations

from collections.abc import Sequence

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.qc.audio_level_check import audio_level_check
from video_uniq_engine.qc.black_check import black_check
from video_uniq_engine.qc.crop_check import crop_check
from video_uniq_engine.qc.temporal_checks import flicker_check, freeze_check
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import QcCheck, Segment

__all__ = ["metric_checks"]

_VIDEO_CHECK_NAMES = ("black_frames", "freeze", "flicker", "crop")


def metric_checks(
    source: MediaInfo,
    output: MediaInfo,
    qc_profile: QcProfile,
    segments: Sequence[Segment] = (),
) -> list[QcCheck]:
    """Build every integrity check; expectations only relax allowances."""
    checks = _video_checks(source, output, qc_profile, segments)
    checks.append(audio_level_check(output, qc_profile, source))
    return checks


def _video_checks(
    source: MediaInfo,
    output: MediaInfo,
    qc_profile: QcProfile,
    segments: Sequence[Segment],
) -> list[QcCheck]:
    """Measure shared video stats once or record failures for every check."""
    try:
        video = metrics.measure_video(output.path)
        source_video = metrics.measure_video(source.path)
    except EngineError as exc:
        details = f"measurement failed: {exc.message}"
        return [QcCheck(name=name, status="fail", details=details) for name in _VIDEO_CHECK_NAMES]
    source_stats = source_video.stats
    return [
        black_check(source, output, video, source_video, qc_profile, segments),
        freeze_check(video, source_stats, qc_profile, segments, source.fps),
        flicker_check(video, source_stats, qc_profile, segments, source.fps),
        crop_check(output, video, qc_profile),
    ]
