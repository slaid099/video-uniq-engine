"""Freeze and flicker checks built on temporal luma statistics."""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Sequence

from video_uniq_engine.qc import metrics
from video_uniq_engine.qc.timeline_frames import output_frame_order, output_rate, source_rate
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import QcCheck, Segment

__all__ = ["flicker_check", "freeze_check"]

_MetricValue = float | int | str | bool | None
# Average luma change below one 8-bit level over 95% of frames is not
# meaningful motion; any real moving source stays above this floor.
_STATIC_YDIF = 1.0
_FLICKER_MIN_FRAMES = 3
_SOURCE_MARGIN = 0.2
_FRAME_EPSILON = 1e-6
# Source and output are separate encodes, so the same source motion may show
# up to roughly two 8-bit levels apart in the two luma-difference sequences.
_YDIF_MATCH_MARGIN = 2.0


def freeze_check(
    video: metrics.VideoMetrics,
    source_stats: metrics.SignalStats,
    profile: QcProfile,
    segments: Sequence[Segment] = (),
    source_fps: float | None = None,
) -> QcCheck:
    """Fail a frozen output only when the source itself was moving.

    A frame timeline may repeat a source frame on purpose. A freeze interval
    whose output frames all map to one source frame is that declared repeat,
    not a stuck render, so only the remaining intervals are judged. The
    original source frame rate names those frames; ``frame_timelines[0]`` may
    already carry a post-segment rate when ``segment_speed`` came first.
    """
    expect = profile.expect or QcExpectations()
    freezes = _unexplained_freezes(video.freeze, profile, segments, source_fps)
    values: dict[str, _MetricValue] = {
        "freeze_intervals": len(video.freeze),
        "unexplained_freeze_intervals": len(freezes),
        "source_ydif_p95": round(source_stats.p95_ydif, 6),
    }
    if not freezes:
        return QcCheck(
            name="freeze",
            status="pass",
            details="no unexplained frozen output interval",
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
        details=f"output froze while the source moved: {freezes}",
        metrics=values,
    )


def flicker_check(
    video: metrics.VideoMetrics,
    source_stats: metrics.SignalStats,
    profile: QcProfile,
    segments: Sequence[Segment] = (),
    source_fps: float | None = None,
) -> QcCheck:
    """Detect brightness alternation that the source does not contain.

    Frame differences after a declared repeated frame are zeros from the
    repeat itself. They are removed before the alternation and p95 guards so
    a legitimate ``frame_repeat`` is not mistaken for brightness flicker.
    A repeat map may also skip source frames at a block boundary; an output
    difference that spans those frames is judged against the source's own
    luma variation instead of against a single source transition. The
    original source frame rate identifies both cases correctly even when
    ``segment_speed`` already changed the stage rate.
    """
    expect = profile.expect or QcExpectations()
    ydif, repeated = _without_repeated_frames(
        video.stats.ydif,
        source_stats,
        profile,
        segments,
        source_fps,
    )
    values = _flicker_values(ydif, source_stats, profile)
    values["repeated_frames_ignored"] = repeated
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


def _unexplained_freezes(
    freezes: tuple[tuple[float, float | None], ...],
    profile: QcProfile,
    segments: Sequence[Segment],
    source_fps: float | None,
) -> list[tuple[float, float | None]]:
    """Return freeze intervals not explained by declared repeated frames."""
    mapped = output_frame_order(
        profile,
        segments,
        source_fps,
        _freeze_frame_count(freezes, profile),
    )
    if mapped is None:
        return list(freezes)
    times, ids = mapped
    return [
        interval for interval in freezes if not _is_repeat_interval(interval, times, ids, profile)
    ]


def _freeze_frame_count(
    freezes: Sequence[tuple[float, float | None]],
    profile: QcProfile,
) -> int:
    """Return enough output frames to inspect every closed freeze interval."""
    if profile.expected_frame_count is not None:
        return profile.expected_frame_count
    fps = _output_fps(profile)
    ends = [
        interval[1] if interval[1] is not None else profile.expected_duration
        for interval in freezes
    ]
    if fps <= 0 or any(end is None for end in ends):
        return 0
    return max((math.ceil(end * fps) + 2 for end in ends if end is not None), default=0)


def _is_repeat_interval(
    interval: tuple[float, float | None],
    times: Sequence[float],
    ids: Sequence[int],
    profile: QcProfile,
) -> bool:
    """Return whether every frame in a freeze interval repeats one source frame.

    Frame times come from the exact timeline map, so a 6-decimal FFmpeg
    timestamp is resolved by tolerance instead of by multiplying an average
    frame rate. ``freeze_start`` names the first frozen frame and
    ``freeze_end`` the first frame after it.
    """
    end = interval[1] if interval[1] is not None else profile.expected_duration
    if end is None or not times:
        return False
    first = max(0, bisect_left(times, interval[0] - _FRAME_EPSILON))
    last = min(len(ids) - 1, bisect_left(times, end - _FRAME_EPSILON) - 1)
    if last < first:
        return False
    return len(set(ids[first : last + 1])) == 1


def _without_repeated_frames(
    ydif: tuple[float, ...],
    source_stats: metrics.SignalStats,
    profile: QcProfile,
    segments: Sequence[Segment],
    source_fps: float | None,
) -> tuple[tuple[float, ...], int]:
    """Drop declared repeats and source-explained block jumps from the basis.

    ``frame_repeat`` repeats source frames and may also skip the source frames
    left inside a block. The output difference across such a block boundary
    covers several source frames at once, so it is compared with the source's
    total luma variation over the same span. A jump the source itself shows is
    motion, not flicker; a jump the source cannot explain stays in the basis.
    Ids without a measured source span (a trim past the statistics or a
    mapped range outside them) are not judged as flicker. Repeated frames are
    always counted so the report keeps naming the declared repeats.
    """
    mapped = output_frame_order(profile, segments, source_fps, len(ydif))
    if mapped is None:
        return ydif, 0
    _, ids = mapped
    if len(ids) < len(ydif):
        return ydif, 0
    offset = _source_frame_offset(profile, source_fps)
    kept: list[float] = []
    repeated = 0
    for index, value in enumerate(ydif):
        if index == 0:
            kept.append(value)
            continue
        step = ids[index] - ids[index - 1]
        if step == 0:
            repeated += 1
            continue
        if step > 1 and _source_explains(
            value,
            ids[index - 1] + offset,
            ids[index] + offset,
            source_stats,
        ):
            continue
        kept.append(value)
    return tuple(kept), repeated


def _source_frame_offset(profile: QcProfile, source_fps: float | None) -> int:
    """Return the source frame an input trim already skipped."""
    if profile.source_start <= 0:
        return 0
    rate = source_rate(source_fps, profile.frame_timelines)
    if rate <= 0:
        return 0
    return round(profile.source_start * rate)


def _source_explains(
    value: float,
    low: int,
    high: int,
    source_stats: metrics.SignalStats,
) -> bool:
    """Return whether the source's own change across a skipped span covers it."""
    if low < 0 or high >= len(source_stats.ydif):
        return True
    variation = sum(source_stats.ydif[low + 1 : high + 1])
    return value <= variation + _YDIF_MATCH_MARGIN


def _output_fps(profile: QcProfile) -> float:
    """Return the final output frame rate of a timeline profile."""
    rate = output_rate(profile)
    return 0.0 if rate is None else rate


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
