"""Black-interval and empty-edge QC check."""

from __future__ import annotations

from collections.abc import Sequence

from video_uniq_engine.qc import frames, metrics
from video_uniq_engine.qc.edge_scan import edge_defects
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.metrics import EdgeDefects
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile, SolidWindow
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
    edges = edge_defects(
        output,
        windows,
        expect,
        segments=segments,
        frame_timelines=profile.frame_timelines,
    )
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
    return [
        interval
        for interval in video.black
        if not expect.black_frames
        and not _declared_window_covers(interval, profile, segments)
        and not _source_covers(interval, source_video.black, source, output, profile, segments)
    ]


def _declared_window_covers(
    interval: tuple[float, float],
    profile: QcProfile,
    segments: Sequence[Segment],
) -> bool:
    """Return whether an output interval maps into a declared prepass window."""
    spans = [(window.start, window.end) for window in profile.intentional_solid_windows]
    if not spans:
        return False
    mapped = tuple(
        frames.map_output_time_to_prepass(
            time,
            segments,
            frame_timelines=profile.frame_timelines,
        )
        for time in interval
    )
    ordered = (min(mapped[0], mapped[1]), max(mapped[0], mapped[1]))
    return _interval_covered(ordered, spans)


def _source_covers(
    interval: tuple[float, float],
    source_intervals: Sequence[tuple[float, float]],
    source: MediaInfo,
    output: MediaInfo,
    profile: QcProfile,
    segments: Sequence[Segment],
) -> bool:
    """Return whether a source black interval or an unmapped gap explains it.

    An unmapped or ambiguous interval has no source frame to compare against,
    so it is not a new black defect. A mapped interval is explained only when
    it lies inside a measured source black interval.
    """
    mapped = _map_interval_to_source(interval, source, output, profile, segments)
    return mapped is None or _interval_covered(mapped, source_intervals)


def _map_interval_to_source(
    interval: tuple[float, float],
    source: MediaInfo,
    output: MediaInfo,
    profile: QcProfile,
    segments: Sequence[Segment],
) -> tuple[float, float] | None:
    """Map one output interval back through the declared timeline.

    ``None`` means the profile changes the timeline without enough information
    to invert the mapping, so the interval cannot claim source inheritance.
    """
    if profile.temporal_mapping == "segment_map" or profile.frame_timelines:
        if not segments and not profile.frame_timelines:
            return None
        try:
            start, end = (
                frames.map_output_time_to_source(
                    time,
                    segments,
                    frame_timelines=profile.frame_timelines,
                    source_start=profile.source_start,
                    intentional_windows=profile.intentional_solid_windows,
                )
                for time in interval
            )
        except ValueError:
            return None
        return (start, end) if start <= end else (end, start)
    if profile.source_start > 0:
        return interval[0] + profile.source_start, interval[1] + profile.source_start
    if _timeline_changed(source, output, profile):
        shifted = _skip_inserted_windows(interval, profile.intentional_solid_windows)
        if shifted is None:
            return None
        interval = shifted
    return interval[0] + profile.source_start, interval[1] + profile.source_start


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


def _skip_inserted_windows(
    interval: tuple[float, float],
    windows: Sequence[SolidWindow],
) -> tuple[float, float] | None:
    """Remove declared inserted time from one output interval.

    A black-flash pre-pass inserts solid clips without advancing source time.
    Subtracting the declared windows maps the remaining output interval back
    to the timeline the inserts interrupted.
    """
    if not windows:
        return None
    start = interval[0] - _window_overlap(0.0, interval[0], windows)
    end = interval[1] - _window_overlap(0.0, interval[1], windows)
    if end - start <= 1e-9:
        return None
    return start, end


def _window_overlap(low: float, high: float, windows: Sequence[SolidWindow]) -> float:
    """Return how much of ``[low, high]`` lies inside declared windows."""
    return sum(max(0.0, min(high, window.end) - max(low, window.start)) for window in windows)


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
