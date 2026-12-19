"""SSIM, PSNR and VMAF checks on an explicitly aligned time grid."""

from __future__ import annotations

import math

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import QcCheck

__all__ = ["psnr_check", "ssim_check", "vmaf_check"]

_MetricValue = float | int | str | bool | None
_DURATION_TOLERANCE = 0.25
_FPS_TOLERANCE = 0.5


def ssim_check(source: MediaInfo, output: MediaInfo, profile: QcProfile) -> QcCheck:
    """Measure SSIM only on a compatible time grid; otherwise skip."""
    blocker = _time_blocker(source, output, profile)
    if blocker is not None:
        return _skip("ssim", blocker, "SSIM needs aligned frame timing")
    scale = _comparison_scale(source, output)
    aligned = profile.time_alignment == "frame_index"
    try:
        value = metrics.measure_ssim(source.path, output.path, scale=scale, frame_aligned=aligned)
    except EngineError as exc:
        return _failure("ssim", exc)
    if value is None:
        return _skip("ssim", "ssim_unavailable", "the SSIM filter printed no value")
    ok = value >= profile.ssim_min
    return QcCheck(
        name="ssim",
        status="pass" if ok else "fail",
        details=f"SSIM {value:.6f}, minimum {profile.ssim_min}",
        metrics={"ssim": round(value, 6), "ssim_min": profile.ssim_min},
    )


def psnr_check(source: MediaInfo, output: MediaInfo, profile: QcProfile) -> QcCheck:
    """Measure PSNR only on a compatible time grid; otherwise skip."""
    blocker = _time_blocker(source, output, profile)
    if blocker is not None:
        return _skip("psnr", blocker, "PSNR needs aligned frame timing")
    scale = _comparison_scale(source, output)
    aligned = profile.time_alignment == "frame_index"
    try:
        value = metrics.measure_psnr(source.path, output.path, scale=scale, frame_aligned=aligned)
    except EngineError as exc:
        return _failure("psnr", exc)
    if value is None:
        return _skip("psnr", "psnr_unavailable", "the PSNR filter printed no value")
    ok = value >= profile.psnr_min
    values: dict[str, _MetricValue] = {
        "psnr": None if math.isinf(value) else round(value, 3),
        "psnr_min": profile.psnr_min,
    }
    return QcCheck(
        name="psnr",
        status="pass" if ok else "fail",
        details=f"PSNR {value:.3f} dB, minimum {profile.psnr_min}",
        metrics=values,
    )


def vmaf_check(source: MediaInfo, output: MediaInfo, profile: QcProfile) -> QcCheck:
    """Run VMAF only after a filter/model preflight, never crash the run."""
    if not metrics.vmaf_available():
        return _skip("vmaf", "vmaf_unavailable", "libvmaf filter or model is unavailable")
    blocker = _time_blocker(source, output, profile)
    if blocker is not None:
        return _skip("vmaf", blocker, "VMAF needs aligned frame timing")
    if not profile.vmaf_applicable:
        return _skip(
            "vmaf",
            "vmaf_not_applicable",
            "the declared effect transform makes VMAF inapplicable",
        )
    scale = _comparison_scale(source, output)
    aligned = profile.time_alignment == "frame_index"
    try:
        value = metrics.measure_vmaf(source.path, output.path, scale=scale, frame_aligned=aligned)
    except EngineError as exc:
        return _skip("vmaf", "vmaf_model_unavailable", exc.message)
    if value is None:
        return _skip("vmaf", "vmaf_unavailable", "the VMAF filter printed no score")
    ok = value >= profile.vmaf_min
    return QcCheck(
        name="vmaf",
        status="pass" if ok else "fail",
        details=f"VMAF {value:.3f}, minimum {profile.vmaf_min}",
        metrics={"vmaf": round(value, 3), "vmaf_min": profile.vmaf_min},
    )


def _time_blocker(source: MediaInfo, output: MediaInfo, profile: QcProfile) -> str | None:
    """Name why a frame-aligned comparison is not valid for this profile."""
    if profile.source_start > 0:
        return "time_map_required"
    if profile.time_alignment == "frame_index":
        if profile.frame_timelines:
            return "time_map_required"
        return None
    if profile.temporal_mapping == "segment_map" or profile.frame_timelines:
        return "time_map_required"
    if _planned_duration_changed(source, profile):
        return "time_map_required"
    if (
        profile.expected_fps is not None
        and abs(profile.expected_fps - source.nominal_fps) > _FPS_TOLERANCE
    ):
        return "time_map_required"
    if abs(output.nominal_fps - source.nominal_fps) > _FPS_TOLERANCE:
        return "time_map_required"
    if abs(output.timeline_duration - source.timeline_duration) > _DURATION_TOLERANCE:
        return "duration_mismatch"
    return None


def _planned_duration_changed(source: MediaInfo, profile: QcProfile) -> bool:
    """Return whether the plan shortens or lengthens the source timeline."""
    if profile.expected_duration is None:
        return False
    return not math.isclose(
        profile.expected_duration,
        source.timeline_duration,
        rel_tol=0.0,
        abs_tol=1e-6,
    )


def _comparison_scale(source: MediaInfo, output: MediaInfo) -> tuple[int, int] | None:
    """Return the explicit scale when geometry changed, else ``None``."""
    if (source.display_width, source.display_height) == (
        output.display_width,
        output.display_height,
    ):
        return None
    return source.display_width, source.display_height


def _skip(name: str, reason: str, details: str) -> QcCheck:
    """Build a reasoned skip for an optional or inapplicable metric."""
    return QcCheck(name=name, status="skip", reason=reason, details=details)


def _failure(name: str, exc: EngineError) -> QcCheck:
    """Turn a failed comparison measurement into a technical failure."""
    return QcCheck(name=name, status="fail", details=f"measurement failed: {exc.message}")
