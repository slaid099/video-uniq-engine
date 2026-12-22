"""Time-map-aware freeze and flicker checks built on temporal luma statistics."""

from __future__ import annotations

import math
from collections.abc import Sequence

from video_uniq_engine.qc import frames, metrics
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import QcCheck, Segment

__all__ = ["flicker_check", "freeze_check"]

_MetricValue = float | int | str | bool | None
# Average luma change below one 8-bit level over 95% of frames is not
# meaningful motion; any real moving source stays above this floor.
_STATIC_YDIF = 1.0
_FLICKER_MIN_FRAMES = 3
_SOURCE_MARGIN = 0.2
# A freeze interval mapped onto at most this many distinct source frames is a
# planned repeat/slow-down rather than a lost picture.
_PLANNED_FREEZE_FRAMES = 1.5
# FFmpeg prints pts_time with six decimals, so a frame boundary can land a few
# millionths of a frame below an integer; snap that rounding noise to the frame.
_FRAME_EPSILON = 1e-3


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
    rate_in = _rate(source_fps, 30.0)
    rate_out = _output_rate(profile, rate_in, output_fps)
    mapped = [
        interval
        for interval in video.freeze
        if not _freeze_is_planned(
            interval,
            video,
            profile,
            segments,
            rate_in,
            rate_out,
        )
    ]
    if not mapped:
        return QcCheck(
            name="freeze",
            status="pass",
            details="frozen output intervals are explained by the time map",
            metrics=values,
        )
    values["unexpected_freeze_intervals"] = len(mapped)
    return QcCheck(
        name="freeze",
        status="fail",
        details=f"output froze while the source moved: {mapped}",
        metrics=values,
    )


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
    expected_stats = _expected_stats(
        ydif,
        video.stats.pts,
        source_stats,
        profile,
        segments,
        rate_in,
        rate_out,
    )
    values = _flicker_values(ydif, expected_stats, profile)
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
    source_fraction = _alternation_fraction(expected_stats.ydif, profile.flicker_ydif)
    values.update(
        alternation_fraction=round(fraction, 6),
        source_alternation_fraction=round(source_fraction, 6),
    )
    flickering = _is_flickering(fraction, source_fraction, ydif, expected_stats, profile)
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


def _has_time_map(profile: QcProfile, segments: Sequence[Segment]) -> bool:
    """Return whether output time can differ from source time."""
    return bool(
        segments
        or profile.frame_timelines
        or profile.source_start > 0
        or profile.intentional_solid_windows
        or profile.temporal_mapping == "segment_map"
    )


def _frame_time(
    frame_index: int,
    pts: Sequence[float],
    output_fps: float,
) -> float:
    """Return the presentation timestamp of one output frame.

    Measured FFmpeg PTS describe VFR output exactly; the average output rate
    is only a fallback for synthetic metrics and CFR streams without PTS.
    """
    if frame_index < len(pts):
        return pts[frame_index]
    return frame_index / output_fps


def _map_frame(
    timestamp: float,
    profile: QcProfile,
    segments: Sequence[Segment],
    source_fps: float,
) -> int | None:
    """Map one output timestamp to its source frame index, if reliable."""
    try:
        source_time = frames.map_output_time_to_source(
            timestamp,
            segments,
            frame_timelines=profile.frame_timelines,
            source_start=profile.source_start,
            intentional_windows=profile.intentional_solid_windows,
        )
    except ValueError:
        return None
    return int(math.floor(source_time * source_fps + _FRAME_EPSILON))


def _expected_stats(
    ydif: tuple[float, ...],
    pts: Sequence[float],
    source_stats: metrics.SignalStats,
    profile: QcProfile,
    segments: Sequence[Segment],
    source_fps: float,
    output_fps: float,
) -> metrics.SignalStats:
    """Build the source luma baseline on the output frame grid.

    Without a declared time map the raw source statistics remain the baseline.
    With a map, a repeated source frame expects zero luma change and adjacent
    mapped frames expect the source difference at the mapped frame. Output
    frames are mapped by their measured PTS, so mixed-speed segments keep
    their real frame positions. Cut gaps, speed skips and unmapped frames
    mirror the observed value so a legitimate retime cannot become a flicker
    defect.
    """
    if not _has_time_map(profile, segments):
        return source_stats
    mapped = [
        _map_frame(_frame_time(index, pts, output_fps), profile, segments, source_fps)
        for index in range(len(ydif))
    ]
    source_ydif = source_stats.ydif
    expected: list[float] = []
    for index, current in enumerate(mapped):
        previous = mapped[index - 1] if index > 0 else None
        observed = ydif[index]
        if current is None or previous is None:
            expected.append(observed)
        elif current == previous:
            expected.append(0.0)
        elif current == previous + 1 and 0 <= current < len(source_ydif):
            expected.append(source_ydif[current])
        else:
            expected.append(observed)
    return metrics.SignalStats(yavg=source_stats.yavg, ydif=tuple(expected))


def _freeze_is_planned(
    interval: tuple[float, float | None],
    video: metrics.VideoMetrics,
    profile: QcProfile,
    segments: Sequence[Segment],
    source_fps: float,
    output_fps: float,
) -> bool:
    """Return whether a freeze interval maps to a planned repeated span."""
    if not _has_time_map(profile, segments):
        return False
    start, raw_end = interval
    end = raw_end
    if end is None:
        end = _fallback_duration(video, profile, output_fps, start)
    try:
        mapped_start = frames.map_output_time_to_source(
            start,
            segments,
            frame_timelines=profile.frame_timelines,
            source_start=profile.source_start,
            intentional_windows=profile.intentional_solid_windows,
        )
        mapped_end = frames.map_output_time_to_source(
            end,
            segments,
            frame_timelines=profile.frame_timelines,
            source_start=profile.source_start,
            intentional_windows=profile.intentional_solid_windows,
        )
    except ValueError:
        return False
    mapped_frames = abs(mapped_end - mapped_start) * source_fps
    return mapped_frames <= _PLANNED_FREEZE_FRAMES


def _fallback_duration(
    video: metrics.VideoMetrics,
    profile: QcProfile,
    output_fps: float,
    start: float,
) -> float:
    """Return an end time for an open freeze interval."""
    if profile.expected_duration is not None:
        return profile.expected_duration
    if video.stats.pts:
        last = video.stats.pts[-1]
        spacing = last / max(1, len(video.stats.pts) - 1) if len(video.stats.pts) > 1 else 0.0
        return last + (spacing if spacing > 0 else 1.0 / output_fps)
    if video.stats.yavg:
        return len(video.stats.yavg) / output_fps
    return start + 0.5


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
