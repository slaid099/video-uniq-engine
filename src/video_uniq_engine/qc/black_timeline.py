"""Source-time coverage rules for measured black output intervals."""

from __future__ import annotations

from collections.abc import Sequence

from video_uniq_engine.qc import frames
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile, SolidWindow
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["declared_window_covers", "source_covers"]

_TOLERANCE = 0.05
_EPSILON = 1e-9


def declared_window_covers(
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
    return _interval_covered(_ordered(mapped[0], mapped[1]), spans)


def source_covers(
    interval: tuple[float, float],
    source_intervals: Sequence[tuple[float, float]],
    source: MediaInfo,
    output: MediaInfo,
    profile: QcProfile,
    segments: Sequence[Segment],
) -> bool:
    """Return whether every mapped piece is source black or an unmapped gap.

    A long black interval can span several output segments, for example when
    a jump cut removes the gap between two source black scenes. Each piece is
    mapped on its own segment or window boundary, so it can inherit its own
    source span.
    """
    pieces = _split_interval(interval, _split_points(interval, profile, segments))
    if not pieces:
        return False
    return all(
        _piece_explained(piece, source_intervals, source, output, profile, segments)
        for piece in pieces
    )


def _split_points(
    interval: tuple[float, float],
    profile: QcProfile,
    segments: Sequence[Segment],
) -> list[float]:
    """Return internal output times where mapping can jump to another source span."""
    start, end = interval
    points = [
        point
        for point in (*_segment_boundaries(segments), *_window_boundaries(profile))
        if start + _EPSILON < point < end - _EPSILON
    ]
    return sorted(set(points))


def _segment_boundaries(segments: Sequence[Segment]) -> list[float]:
    """Return cumulative rendered output boundaries between segments."""
    boundaries: list[float] = []
    offset = 0.0
    for index, segment in enumerate(segments):
        if segment.speed > 0:
            offset += (segment.end - segment.start) / segment.speed
        if index < len(segments) - 1:
            boundaries.append(offset)
    return boundaries


def _window_boundaries(profile: QcProfile) -> list[float]:
    """Return declared prepass solid-window edges used as extra split points."""
    return [
        edge for window in profile.intentional_solid_windows for edge in (window.start, window.end)
    ]


def _split_interval(interval: tuple[float, float], cuts: list[float]) -> list[tuple[float, float]]:
    """Split one interval at every cut point, dropping zero-width pieces."""
    edges = sorted({interval[0], interval[1], *cuts})
    return [
        (start, end) for start, end in zip(edges, edges[1:], strict=False) if end - start > _EPSILON
    ]


def _piece_explained(
    piece: tuple[float, float],
    source_intervals: Sequence[tuple[float, float]],
    source: MediaInfo,
    output: MediaInfo,
    profile: QcProfile,
    segments: Sequence[Segment],
) -> bool:
    """Return whether one output piece is declared, unmapped or source black."""
    if declared_window_covers(piece, profile, segments):
        return True
    mapped = _map_interval_to_source(piece, source, output, profile, segments)
    if mapped is None:
        return True
    return _covered_outside_gaps(mapped, source_intervals, _cut_gaps(segments))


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
        return _map_through_declared(interval, source, profile, segments)
    if profile.source_start > 0:
        return _map_pure_trim(interval, source, profile)
    if _timeline_changed(source, output, profile):
        shifted = _skip_inserted_windows(interval, profile.intentional_solid_windows)
        if shifted is None:
            return None
        interval = shifted
    return _ordered(interval[0], interval[1])


def _map_through_declared(
    interval: tuple[float, float],
    source: MediaInfo,
    profile: QcProfile,
    segments: Sequence[Segment],
) -> tuple[float, float] | None:
    """Map one interval through the profile's exact time map."""
    try:
        start, end = (
            frames.map_output_time_to_source(
                time,
                segments,
                frame_timelines=profile.frame_timelines,
                source_start=profile.source_start,
                source_fps=source.nominal_fps,
                intentional_windows=profile.intentional_solid_windows,
            )
            for time in interval
        )
    except ValueError:
        return None
    return _ordered(start, end)


def _map_pure_trim(
    interval: tuple[float, float],
    source: MediaInfo,
    profile: QcProfile,
) -> tuple[float, float] | None:
    """Map one interval through a bare fractional input trim."""
    try:
        start, end = (
            frames.map_output_time_to_source(
                time,
                (),
                source_start=profile.source_start,
                source_fps=source.nominal_fps,
            )
            for time in interval
        )
    except ValueError:
        return None
    return _ordered(start, end)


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
    if end - start <= _EPSILON:
        return None
    return start, end


def _window_overlap(low: float, high: float, windows: Sequence[SolidWindow]) -> float:
    """Return how much of ``[low, high]`` lies inside declared windows."""
    return sum(max(0.0, min(high, window.end) - max(low, window.start)) for window in windows)


def _cut_gaps(segments: Sequence[Segment]) -> list[tuple[float, float]]:
    """Return source intervals removed between consecutive playback segments."""
    gaps: list[tuple[float, float]] = []
    for left, right in zip(segments, segments[1:], strict=False):
        if right.start - left.end > _EPSILON:
            gaps.append((left.end, right.start))
    return gaps


def _covered_outside_gaps(
    mapped: tuple[float, float],
    source_intervals: Sequence[tuple[float, float]],
    gaps: Sequence[tuple[float, float]],
) -> bool:
    """Check mapped source pieces except time removed by cut gaps."""
    if mapped[1] - mapped[0] <= _EPSILON:
        return True
    remaining = [mapped]
    for gap_start, gap_end in gaps:
        remaining = _subtract_gap(remaining, gap_start, gap_end)
    positive = [piece for piece in remaining if piece[1] - piece[0] > _EPSILON]
    return all(_interval_covered(piece, source_intervals) for piece in positive)


def _subtract_gap(
    pieces: Sequence[tuple[float, float]],
    gap_start: float,
    gap_end: float,
) -> list[tuple[float, float]]:
    """Remove one unmapped source gap from a list of mapped intervals."""
    remaining: list[tuple[float, float]] = []
    for start, end in pieces:
        if end <= gap_start or start >= gap_end:
            remaining.append((start, end))
            continue
        if start < gap_start:
            remaining.append((start, gap_start))
        if end > gap_end:
            remaining.append((gap_end, end))
    return remaining


def _ordered(start: float, end: float) -> tuple[float, float]:
    """Return an interval with its endpoints in ascending order."""
    return (start, end) if start <= end else (end, start)


def _interval_covered(
    interval: tuple[float, float],
    spans: Sequence[tuple[float, float]],
) -> bool:
    """Return whether a black interval is fully inside a declared span."""
    start, end = interval
    return any(
        span_start - _TOLERANCE <= start and end <= span_end + _TOLERANCE
        for span_start, span_end in spans
    )
