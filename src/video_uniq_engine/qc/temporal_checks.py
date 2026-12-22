"""Time-map-aware freeze and flicker checks built on temporal luma statistics."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from video_uniq_engine.qc import metrics
from video_uniq_engine.qc.temporal_baseline import expected_stats, freeze_is_planned
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import QcCheck, Segment

__all__ = ["flicker_check", "freeze_check"]

_MetricValue = float | int | str | bool | None
# Average luma change below one 8-bit level over 95% of frames is not
# meaningful motion; any real moving source stays above this floor.
_STATIC_YDIF = 1.0
_FLICKER_MIN_FRAMES = 3
_SOURCE_MARGIN = 0.2


def freeze_check(
    video: metrics.VideoMetrics,
    source_stats: metrics.SignalStats,
    profile: QcProfile,
    *,
    segments: Sequence[Segment] = (),
    source_fps: float | None = None,
    output_fps: float | None = None,
) -> QcCheck:
    """Fail a frozen output only when the source itself was moving.

    A freeze fully explained by the declared time map (a repeated frame block
    or a slowed source span) is legitimate and passes.
    """
    expect = profile.expect or QcExpectations()
    values: dict[str, _MetricValue] = {
        "freeze_intervals": len(video.freeze),
        "source_ydif_p95": round(source_stats.p95_ydif, 6),
    }
    if not video.freeze:
        return _freeze_result("pass", "no frozen output interval", values)
    if expect.static or source_stats.p95_ydif < _STATIC_YDIF:
        return QcCheck(
            name="freeze",
            status="skip",
            reason="static_source",
            details="the source is static or the effect declares a static scene",
            metrics=values,
        )
    rate_in = _rate(source_fps, 30.0)
    rate_out = _output_rate(profile, rate_in, output_fps)
    mapped = [
        interval
        for interval in video.freeze
        if not freeze_is_planned(interval, video, profile, segments, rate_in, rate_out)
    ]
    if not mapped:
        return _freeze_result(
            "pass",
            "frozen output intervals are explained by the time map",
            values,
        )
    values["unexpected_freeze_intervals"] = len(mapped)
    return _freeze_result(
        "fail",
        f"output froze while the source moved: {mapped}",
        values,
    )


def _freeze_result(
    status: Literal["pass", "fail"],
    details: str,
    values: dict[str, _MetricValue],
) -> QcCheck:
    """Build a freeze check from its status, details and measured values."""
    return QcCheck(name="freeze", status=status, details=details, metrics=values)


def flicker_check(
    video: metrics.VideoMetrics,
    source_stats: metrics.SignalStats,
    profile: QcProfile,
    *,
    segments: Sequence[Segment] = (),
    source_fps: float | None = None,
    output_fps: float | None = None,
) -> QcCheck:
    """Detect brightness alternation that the mapped source does not contain."""
    expect = profile.expect or QcExpectations()
    ydif = video.stats.ydif
    rate_in = _rate(source_fps, 30.0)
    rate_out = _output_rate(profile, rate_in, output_fps)
    expected = expected_stats(
        ydif,
        video.stats.pts,
        source_stats,
        profile,
        segments,
        rate_in,
        rate_out,
    )
    values = _flicker_values(ydif, expected, profile)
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
    source_fraction = _alternation_fraction(expected.ydif, profile.flicker_ydif)
    values.update(
        alternation_fraction=round(fraction, 6),
        source_alternation_fraction=round(source_fraction, 6),
    )
    flickering = _is_flickering(fraction, source_fraction, ydif, expected, profile)
    details = (
        "flicker-like brightness alternation not present in the source"
        if flickering
        else "no unexplained brightness alternation"
    )
    return _flicker_result(not flickering, details, values)


def _rate(value: float | None, default: float) -> float:
    """Return a positive frame rate or ``default``."""
    return value if value is not None and value > 0 else default


def _output_rate(profile: QcProfile, source_rate: float, output_fps: float | None) -> float:
    """Return the frame rate of the rendered timeline used for sampling."""
    if profile.expected_fps is not None and profile.expected_fps > 0:
        return profile.expected_fps
    return _rate(output_fps, source_rate)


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
