"""Freeze and flicker checks built on temporal luma statistics."""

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
_FRAME_EPSILON = 1e-6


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
    The original source frame rate identifies repeated frames correctly even
    when ``segment_speed`` already changed the stage rate.
    """
    expect = profile.expect or QcExpectations()
    ydif, repeated = _without_repeated_frames(video.stats.ydif, profile, segments, source_fps)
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
    ids = _output_frame_ids(
        profile,
        segments,
        _freeze_frame_count(freezes, profile),
        source_fps,
    )
    if ids is None:
        return list(freezes)
    output_fps = _output_fps(profile)
    return [
        interval
        for interval in freezes
        if not _is_repeat_interval(interval, ids, output_fps, profile)
    ]


def _freeze_frame_count(
    freezes: Sequence[tuple[float, float | None]],
    profile: QcProfile,
) -> int:
    """Return enough output frames to inspect every closed freeze interval."""
    fps = _output_fps(profile)
    ends = [
        interval[1] if interval[1] is not None else profile.expected_duration
        for interval in freezes
    ]
    if fps <= 0 or any(end is None for end in ends):
        return 0
    return max((math.ceil(end * fps) + 1 for end in ends if end is not None), default=0)


def _is_repeat_interval(
    interval: tuple[float, float | None],
    ids: Sequence[int],
    output_fps: float,
    profile: QcProfile,
) -> bool:
    """Return whether every frame in a freeze interval repeats one source frame.

    ``freeze_start`` names the first frozen frame and ``freeze_end`` the first
    frame after it, so the span includes ``first`` and excludes ``end``. The
    frame before ``first`` is outside the frozen run and must not be compared.
    """
    end = interval[1] if interval[1] is not None else profile.expected_duration
    if end is None or output_fps <= 0 or len(ids) < 2:
        return False
    first = max(0, math.floor(interval[0] * output_fps + _FRAME_EPSILON))
    last = min(len(ids) - 1, math.ceil(end * output_fps) - 1)
    if last < first:
        return False
    return len(set(ids[first : last + 1])) == 1


def _without_repeated_frames(
    ydif: tuple[float, ...],
    profile: QcProfile,
    segments: Sequence[Segment],
    source_fps: float | None,
) -> tuple[tuple[float, ...], int]:
    """Drop luma differences that only reflect a declared repeated frame."""
    ids = _output_frame_ids(profile, segments, len(ydif), source_fps)
    if ids is None or len(ids) != len(ydif):
        return ydif, 0
    kept = tuple(
        value for index, value in enumerate(ydif) if index == 0 or ids[index] != ids[index - 1]
    )
    return kept, len(ydif) - len(kept)


def _output_frame_ids(
    profile: QcProfile,
    segments: Sequence[Segment],
    count: int,
    source_fps: float | None = None,
) -> list[int] | None:
    """Map every output frame to the source frame it shows, or return ``None``.

    The map only exists when the profile declares frame timelines; without one
    the checks keep their source-relative behavior instead of guessing. The
    original source rate wins over ``frame_timelines[0].source_fps``, because
    a preceding ``segment_speed`` makes that field a post-segment average rate.
    """
    output_fps = _output_fps(profile)
    if not profile.frame_timelines or count <= 0 or output_fps <= 0:
        return None
    rate = source_fps if source_fps is not None and source_fps > 0 else None
    if rate is None:
        rate = profile.frame_timelines[0].source_fps
    if rate <= 0:
        return None
    ids: list[int] = []
    for index in range(count):
        source_time = frames.map_output_time_to_source(
            (index + 0.5) / output_fps,
            segments,
            frame_timelines=profile.frame_timelines,
            inserted_windows=profile.intentional_solid_windows,
            source_start=profile.source_start,
        )
        ids.append(math.floor(source_time * rate + _FRAME_EPSILON))
    return ids


def _output_fps(profile: QcProfile) -> float:
    """Return the final output frame rate of a timeline profile."""
    if profile.expected_fps is not None:
        return profile.expected_fps
    if profile.frame_timelines:
        return profile.frame_timelines[-1].output_fps
    return 0.0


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
