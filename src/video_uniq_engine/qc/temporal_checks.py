"""Freeze and flicker checks built on temporal luma statistics."""

from __future__ import annotations

from video_uniq_engine.qc import metrics
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import QcCheck

__all__ = ["flicker_check", "freeze_check"]

_MetricValue = float | int | str | bool | None
# Average luma change under two 8-bit levels over 95% of frames is visually
# static (tiny sparse-motion fixtures sit near 1.0), not meaningful motion.
_STATIC_YDIF = 2.0
_FLICKER_MIN_FRAMES = 3
_SOURCE_MARGIN = 0.2


def freeze_check(
    video: metrics.VideoMetrics,
    source_stats: metrics.SignalStats,
    profile: QcProfile,
) -> QcCheck:
    """Fail a frozen output only when the source itself was moving."""
    expect = profile.expect or QcExpectations()
    values: dict[str, _MetricValue] = {
        "freeze_intervals": len(video.freeze),
        "source_ydif_p95": round(source_stats.p95_ydif, 6),
    }
    if not video.freeze:
        return QcCheck(
            name="freeze",
            status="pass",
            details="no frozen output interval",
            metrics=values,
        )
    if expect.static or source_stats.p95_ydif < _STATIC_YDIF:
        return QcCheck(
            name="freeze",
            status="skip",
            reason="static_source",
            details="the source is static or the effect declares a static scene",
            metrics=values,
        )
    return QcCheck(
        name="freeze",
        status="fail",
        details=f"output froze while the source moved: {video.freeze}",
        metrics=values,
    )


def flicker_check(
    video: metrics.VideoMetrics,
    source_stats: metrics.SignalStats,
    profile: QcProfile,
) -> QcCheck:
    """Detect brightness alternation that the source does not contain."""
    expect = profile.expect or QcExpectations()
    ydif = video.stats.ydif
    values = _flicker_values(ydif, source_stats, profile)
    if expect.flicker:
        return _flicker_result(True, "brightness alternation is declared by the effect", values)
    if len(ydif) < _FLICKER_MIN_FRAMES:
        return QcCheck(
            name="flicker",
            status="skip",
            reason="insufficient_frames",
            details="fewer than three frame differences cannot prove flicker",
            metrics=values,
        )
    fraction = _alternation_fraction(ydif, profile.flicker_ydif)
    source_fraction = _alternation_fraction(source_stats.ydif, profile.flicker_ydif)
    values.update(
        alternation_fraction=round(fraction, 6),
        source_alternation_fraction=round(source_fraction, 6),
    )
    flickering = _is_flickering(fraction, source_fraction, ydif, source_stats, profile)
    details = (
        "flicker-like brightness alternation not present in the source"
        if flickering
        else "no unexplained brightness alternation"
    )
    return _flicker_result(not flickering, details, values)


def _flicker_values(
    ydif: tuple[float, ...],
    source_stats: metrics.SignalStats,
    profile: QcProfile,
) -> dict[str, _MetricValue]:
    """Describe per-frame luma differences and the configured thresholds."""
    return {
        "ydif_p95": round(metrics.percentile(ydif, 95.0), 6),
        "ydif_median": round(metrics.percentile(ydif, 50.0), 6),
        "ydif_threshold": profile.flicker_ydif,
        "source_ydif_p95": round(source_stats.p95_ydif, 6),
    }


def _is_flickering(
    fraction: float,
    source_fraction: float,
    ydif: tuple[float, ...],
    source_stats: metrics.SignalStats,
    profile: QcProfile,
) -> bool:
    """Return whether alternation or sustained frame changes exceed the guards."""
    p95 = metrics.percentile(ydif, 95.0)
    median = metrics.percentile(ydif, 50.0)
    alternating = (
        fraction > profile.flicker_fraction and fraction > source_fraction + _SOURCE_MARGIN
    )
    sustained = median > profile.flicker_ydif
    return p95 > profile.flicker_ydif and (
        alternating or (p95 > source_stats.p95_ydif * profile.flicker_source_ratio and sustained)
    )


def _flicker_result(
    ok: bool,
    details: str,
    values: dict[str, _MetricValue],
) -> QcCheck:
    """Build the final flicker check."""
    return QcCheck(
        name="flicker",
        status="pass" if ok else "fail",
        details=details,
        metrics=values,
    )


def _alternation_fraction(values: tuple[float, ...], threshold: float) -> float:
    """Return how often consecutive frame differences cross the threshold."""
    high = [value > threshold for value in values]
    toggles = sum(1 for left, right in zip(high, high[1:], strict=False) if left != right)
    return toggles / max(1, len(high) - 1)
