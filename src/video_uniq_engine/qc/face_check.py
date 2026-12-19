"""Runtime face-preservation guard built on the offline face metric."""

from __future__ import annotations

import math

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.metrics import FaceMetrics
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import QcCheck

__all__ = ["face_preservation_check"]


def face_preservation_check(
    source: MediaInfo,
    output: MediaInfo,
    profile: QcProfile,
) -> QcCheck:
    """Check that source faces survive with matched boxes and crop quality.

    The aggregate rule tolerates partial per-frame detection and several
    faces: at least ``face_match_ratio_min`` of all source detections must
    match an output face, mean matched-face confidence may not fall below
    ``face_confidence_ratio_min`` of the source and mean crop similarity must
    clear the SSIM/PSNR thresholds. A source without any detected face skips
    with ``no_faces``; a real face that disappears has zero matched regions
    and fails. Result and source lengths are compared on their common sampled
    frames, so a shorter or longer output still gets a verdict.
    """
    try:
        measured = metrics.measure_faces(
            source.path,
            output.path,
            max_width=profile.face_max_width,
            sample_fps=profile.face_sample_fps,
        )
    except EngineError as exc:
        return _failure(f"measurement failed: {exc.message}")
    values = _values(measured, profile)
    if measured.error is not None:
        return _failure(f"measurement failed: {measured.error}", values)
    if measured.reason == "no_frames":
        return _skip("no_frames", "no sampled frame was available for comparison", values)
    if measured.no_faces or measured.reason == "no_faces":
        return _skip("no_faces", "no face was detected in the source sample", values)
    return _verdict(measured, profile, values)


def _verdict(
    measured: FaceMetrics,
    profile: QcProfile,
    values: dict[str, float | int | str | bool | None],
) -> QcCheck:
    """Apply the aggregate ratio and crop thresholds to measured faces."""
    source_faces = measured.source_faces
    match_ratio = measured.matched_regions / source_faces if source_faces else 0.0
    confidence_ratio = _confidence_ratio(measured)
    values["match_ratio"] = round(match_ratio, 6)
    values["confidence_ratio"] = None if confidence_ratio is None else round(confidence_ratio, 6)
    failed = _failed_metrics(measured, profile, match_ratio, confidence_ratio)
    if failed:
        return QcCheck(
            name="face_preservation",
            status="fail",
            details=f"face preservation failed: {', '.join(failed)}",
            metrics=values,
        )
    return QcCheck(
        name="face_preservation",
        status="pass",
        details="source faces survived with matched boxes and crop similarity",
        metrics=values,
    )


def _failed_metrics(
    measured: FaceMetrics,
    profile: QcProfile,
    match_ratio: float,
    confidence_ratio: float | None,
) -> list[str]:
    """List every face-guard threshold the output misses."""
    failed: list[str] = []
    if measured.matched_regions == 0 or match_ratio < profile.face_match_ratio_min:
        failed.append(
            f"matched_regions {measured.matched_regions}/{measured.source_faces} "
            f"below {profile.face_match_ratio_min}"
        )
    if confidence_ratio is None or confidence_ratio < profile.face_confidence_ratio_min:
        failed.append(f"confidence_ratio below {profile.face_confidence_ratio_min}")
    if measured.crop_ssim_mean is None or measured.crop_ssim_mean < profile.face_ssim_min:
        failed.append(f"crop_ssim_mean below {profile.face_ssim_min}")
    if measured.crop_psnr_mean is None or measured.crop_psnr_mean < profile.face_psnr_min:
        failed.append(f"crop_psnr_mean below {profile.face_psnr_min}")
    return failed


def _confidence_ratio(measured: FaceMetrics) -> float | None:
    """Return mean output/source detector confidence when measurable."""
    source = measured.source_mean_confidence
    output = measured.output_mean_confidence
    if source is None or output is None or source <= 0:
        return None
    return output / source


def _values(
    measured: FaceMetrics,
    profile: QcProfile,
) -> dict[str, float | int | str | bool | None]:
    """Expose measured face evidence and configured thresholds in metrics."""
    return {
        "frames_compared": measured.frames_compared,
        "source_faces": measured.source_faces,
        "output_faces": measured.output_faces,
        "matched_regions": measured.matched_regions,
        "source_mean_confidence": _finite(measured.source_mean_confidence),
        "output_mean_confidence": _finite(measured.output_mean_confidence),
        "crop_ssim_mean": _finite(measured.crop_ssim_mean),
        "crop_ssim_min": _finite(measured.crop_ssim_min),
        "crop_psnr_mean": _finite(measured.crop_psnr_mean),
        "crop_psnr_min": _finite(measured.crop_psnr_min),
        "face_ssim_min": profile.face_ssim_min,
        "face_psnr_min": profile.face_psnr_min,
        "face_match_ratio_min": profile.face_match_ratio_min,
        "face_confidence_ratio_min": profile.face_confidence_ratio_min,
    }


def _finite(value: float | None) -> float | None:
    """Round a finite metric and replace infinities with null for JSON."""
    if value is None or not math.isfinite(value):
        return None
    return round(value, 6)


def _skip(
    reason: str,
    details: str,
    values: dict[str, float | int | str | bool | None],
) -> QcCheck:
    """Build a reasoned face skip for an inapplicable measurement."""
    return QcCheck(
        name="face_preservation",
        status="skip",
        reason=reason,
        details=details,
        metrics=values,
    )


def _failure(
    details: str,
    values: dict[str, float | int | str | bool | None] | None = None,
) -> QcCheck:
    """Build a technical face-check failure."""
    return QcCheck(
        name="face_preservation",
        status="fail",
        details=details,
        metrics=values or {},
    )
