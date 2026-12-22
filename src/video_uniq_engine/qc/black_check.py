"""Black-interval and empty-edge QC check."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from video_uniq_engine.qc import frames, metrics
from video_uniq_engine.qc.edge_scan import edge_defects
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.metrics import EdgeDefects
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import QcCheck, Segment

__all__ = ["black_check"]

_MIN_EDGE_FRAME = 16
_TOLERANCE = 0.05
_MetricValue = float | int | str | bool | None


def black_check(
    source: MediaInfo,
    output: MediaInfo,
    video: metrics.VideoMetrics,
    source_video: metrics.VideoMetrics,
    profile: QcProfile,
    segments: Sequence[Segment] = (),
) -> QcCheck:
    """Detect unexpected full-black intervals, bars and empty corners."""
    expect = profile.expect or QcExpectations()
    unexpected = _unexpected_black(video, source_video, source, output, profile, segments)
    values: dict[str, _MetricValue] = {
        "black_intervals": len(video.black),
        "unexpected_black_intervals": len(unexpected),
    }
    if expect.black_frames:
        values["black_frames_declared"] = True
        return _result(values, True, "the effect declares black output frames")
    if min(output.width, output.height) < _MIN_EDGE_FRAME:
        return QcCheck(
            name="black_frames",
            status="skip",
            reason="frame_too_small",
            details="a frame below 16 px cannot be edge-scanned reliably",
            metrics=values,
        )
    windows = profile.intentional_solid_windows
    mapped = _mapped_samples(source, output, profile, segments)
    edges = edge_defects(output, windows, expect, mapped)
    source_edges = edge_defects(source, (), None)
    if edges is None:
        return QcCheck(
            name="black_frames",
            status="skip",
            reason="frame_sampling_unavailable",
            details="no sampled frames were available for an edge scan",
            metrics=values,
        )
    values.update(_edge_metrics(edges, source_edges))
    ok = not unexpected and _edges_ok(source, source_video, edges, source_edges, expect)
    details = (
        "no unexpected black frames, bars or empty corners"
        if ok
        else f"unexpected black intervals {unexpected} or empty edges"
    )
    return _result(values, ok, details)


def _unexpected_black(
    video: metrics.VideoMetrics,
    source_video: metrics.VideoMetrics,
    source: MediaInfo,
    output: MediaInfo,
    profile: QcProfile,
    segments: Sequence[Segment] = (),
) -> list[tuple[float, float]]:
    """Return black intervals that neither the source nor the plan declares.

    Source intervals are recorded in source time. Each output interval is
    mapped back through ``source_start``, the segment plan and any declared
    inserted solid windows before the comparison, so a trimmed, retimed or
    black-flash-extended inherited scene stays explained.
    """
    expect = profile.expect or QcExpectations()
    spans = [(window.start, window.end) for window in profile.intentional_solid_windows]
    return [
        interval
        for interval in video.black
        if not expect.black_frames
        and not _interval_covered(interval, spans)
        and not _source_covers(interval, source_video.black, source, output, profile, segments)
    ]


def _source_covers(
    interval: tuple[float, float],
    source_intervals: Sequence[tuple[float, float]],
    source: MediaInfo,
    output: MediaInfo,
    profile: QcProfile,
    segments: Sequence[Segment],
) -> bool:
    """Return whether a source black interval or an unmapped gap explains output.

    Only a black interval that maps onto a mapped source frame can be a new
    defect. An interval that maps to no source frame is a gap: it lies inside
    inserted content, past the segment plan or on a changed timeline without a
    map. Such a gap is treated as explained, not as a new black defect.
    """
    mapped = _map_interval_to_source(interval, source, output, profile, segments)
    if mapped is None:
        return True
    return _interval_covered(mapped, source_intervals)


def _map_interval_to_source(
    interval: tuple[float, float],
    source: MediaInfo,
    output: MediaInfo,
    profile: QcProfile,
    segments: Sequence[Segment],
) -> tuple[float, float] | None:
    """Map one output interval back through the declared timeline.

    ``None`` means the interval has no source frame: inserted content or a
    segment-plan gap absorbed it, or the profile changed the timeline without
    a map. Gaps must not become black defects, while a mapped interval outside
    every source black interval still does.
    """
    planned = profile.temporal_mapping == "segment_map" or bool(profile.frame_timelines)
    if planned:
        if not segments and not profile.frame_timelines:
            return None
        return frames.map_output_interval_to_source(
            interval[0],
            interval[1],
            segments,
            frame_timelines=profile.frame_timelines,
            inserted_windows=profile.intentional_solid_windows,
            source_start=profile.source_start,
            output_fps=output.fps,
        )
    if profile.source_start > 0 or profile.intentional_solid_windows:
        return frames.map_output_interval_to_source(
            interval[0],
            interval[1],
            (),
            inserted_windows=profile.intentional_solid_windows,
            source_start=profile.source_start,
        )
    if _timeline_changed(source, output, profile):
        return None
    return interval


def _mapped_samples(
    source: MediaInfo,
    output: MediaInfo,
    profile: QcProfile,
    segments: Sequence[Segment],
) -> Callable[[float], bool] | None:
    """Return a predicate for samples that still hold a source frame.

    ``None`` means every sample maps, so the edge scan keeps its old behavior.
    A rejecting predicate marks a gap: inserted content, output past the
    segment plan, or a changed timeline without a map. Such a gap cannot be a
    new black defect.
    """
    planned = profile.temporal_mapping == "segment_map" or bool(profile.frame_timelines)
    if planned:
        if not segments and not profile.frame_timelines:
            return _never
        total = frames.segment_output_duration(segments) if segments else None
        tolerance = 0.5 / max(output.fps, 1.0)
        windows = profile.intentional_solid_windows

        def mapped(time: float) -> bool:
            if any(window.start <= time <= window.end for window in windows):
                return False
            if total is None:
                return True
            stage_time = frames.map_output_time_to_source(
                time,
                (),
                frame_timelines=profile.frame_timelines,
                inserted_windows=windows,
            )
            return stage_time <= total + tolerance

        return mapped
    if profile.source_start > 0 or profile.intentional_solid_windows:
        windows = profile.intentional_solid_windows
        return lambda time: not any(window.start <= time <= window.end for window in windows)
    if _timeline_changed(source, output, profile):
        return _never
    return None


def _never(time: float) -> bool:
    """Reject every sampled timestamp of an unmapped timeline."""
    return False


def _timeline_changed(source: MediaInfo, output: MediaInfo, profile: QcProfile) -> bool:
    """Return whether the planned output leaves the source timeline.

    A duration declared by the plan wins over the measured output, because the
    encoder may round a frame. The one-frame tolerance keeps ordinary encoding
    drift from disabling identity inheritance.
    """
    duration = profile.expected_duration
    if duration is None:
        duration = output.timeline_duration
    tolerance = max(1.0 / max(source.fps, 1.0), 0.01)
    return abs(duration - source.timeline_duration) > tolerance


def _edges_ok(
    source: MediaInfo,
    source_video: metrics.VideoMetrics,
    edges: EdgeDefects,
    source_edges: EdgeDefects | None,
    expect: QcExpectations,
) -> bool:
    """Return whether sampled edges, bars and corners are explained."""
    inherited_black = (source_edges is not None and source_edges.black > 0) or _source_is_dark(
        source, source_video
    )
    inherited_corners = source_edges is not None and source_edges.corners > 0
    return (
        (edges.black == 0 or inherited_black)
        and (edges.corners == 0 or inherited_corners or expect.dark_corners)
        and _bars_allowed(
            edges.letterbox > 0 and (source_edges is None or source_edges.letterbox == 0),
            edges.pillarbox > 0 and (source_edges is None or source_edges.pillarbox == 0),
            expect,
        )
    )


def _result(
    values: dict[str, _MetricValue],
    ok: bool,
    details: str,
) -> QcCheck:
    """Build the final pass or fail check with its measured values."""
    return QcCheck(
        name="black_frames",
        status="pass" if ok else "fail",
        details=details,
        metrics=values,
    )


def _edge_metrics(edges: EdgeDefects, source_edges: EdgeDefects | None) -> dict[str, _MetricValue]:
    """Describe the sampled output and source edge counts."""
    source = source_edges or EdgeDefects(0, 0, 0, 0)
    return {
        "letterbox_frames": edges.letterbox,
        "pillarbox_frames": edges.pillarbox,
        "dark_corner_frames": edges.corners,
        "black_frame_frames": edges.black,
        "source_letterbox_frames": source.letterbox,
        "source_pillarbox_frames": source.pillarbox,
        "source_dark_corner_frames": source.corners,
        "source_black_frame_frames": source.black,
        "edge_scan": "sampled",
    }


def _source_is_dark(source: MediaInfo, video: metrics.VideoMetrics) -> bool:
    """Return whether the source is almost entirely black on its own."""
    total = sum(end - start for start, end in video.black)
    return total >= source.timeline_duration * 0.9


def _bars_allowed(letterbox: bool, pillarbox: bool, expect: QcExpectations) -> bool:
    """Return whether the declared expectation explains detected bars."""
    if not letterbox and not pillarbox:
        return True
    if expect.bars == "both":
        return True
    if letterbox and not pillarbox:
        return expect.bars == "letterbox"
    if pillarbox and not letterbox:
        return expect.bars == "pillarbox"
    return False


def _interval_covered(interval: tuple[float, float], spans: Sequence[tuple[float, float]]) -> bool:
    """Return whether a black interval is fully inside a declared span."""
    start, end = interval
    return any(
        span_start - _TOLERANCE <= start and end <= span_end + _TOLERANCE
        for span_start, span_end in spans
    )
