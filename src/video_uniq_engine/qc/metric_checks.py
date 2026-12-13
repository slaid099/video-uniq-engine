"""Objective picture and audio checks built on measured FFmpeg metrics.

The checks are opt-in: a :class:`QcProfile` without an ``expect`` block keeps
the original QC set exactly. Every metric check separates a technical failure
from an expected, effect-declared behaviour; an unavailable optional metric is
reported as ``skip`` with a machine-readable reason.
"""

from __future__ import annotations

from collections.abc import Sequence

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.qc.audio_level_check import audio_level_check
from video_uniq_engine.qc.black_check import black_check
from video_uniq_engine.qc.comparison_checks import psnr_check, ssim_check, vmaf_check
from video_uniq_engine.qc.crop_check import crop_check
from video_uniq_engine.qc.temporal_checks import flicker_check, freeze_check
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import QcCheck, Segment

__all__ = ["metric_checks"]


def metric_checks(
    source: MediaInfo,
    output: MediaInfo,
    qc_profile: QcProfile,
    segments: Sequence[Segment] = (),
) -> list[QcCheck]:
    """Build every objective metric check declared by a QC profile."""
    if qc_profile.expect is None:
        return []
    try:
        video = metrics.measure_video(output.path)
        source_video = metrics.measure_video(source.path)
    except EngineError as exc:
        return [
            QcCheck(
                name="objective_metrics",
                status="fail",
                details=f"measurement failed: {exc.message}",
            )
        ]
    source_stats = source_video.stats
    return [
        black_check(source, output, video, source_video, qc_profile, segments),
        freeze_check(video, source_stats, qc_profile),
        flicker_check(video, source_stats, qc_profile),
        crop_check(output, video, qc_profile),
        ssim_check(source, output, qc_profile),
        psnr_check(source, output, qc_profile),
        vmaf_check(source, output, qc_profile),
        audio_level_check(output, qc_profile),
    ]
