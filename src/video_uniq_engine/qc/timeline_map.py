"""Exact output-to-source time and frame mapping for QC checks."""

from __future__ import annotations

import math
from collections.abc import Sequence

from video_uniq_engine.schemas.qc.models import FrameTimeline, QcProfile, SolidWindow
from video_uniq_engine.schemas.result.models import Segment

__all__ = [
    "map_output_interval_to_source",
    "map_output_time_to_source",
    "output_frame_order",
    "segment_output_duration",
]

_TIME_EPSILON = 1e-9


def map_output_time_to_source(
    time: float,
    segments: Sequence[Segment],
    *,
    frame_timelines: Sequence[FrameTimeline] = (),
    inserted_windows: Sequence[SolidWindow] = (),
    source_start: float = 0.0,
) -> float:
    """Map a timestamp in the rendered timeline back to the source timeline.

    Args:
        time: Timestamp in the rendered output, in seconds.
        segments: Segments in playback order with their speeds.
        frame_timelines: Exact frame maps in profile order. They are applied
            in reverse, because each map turns its output time into the time
            its own stage received.
        inserted_windows: Output-time stretches of clips inserted without
            consuming source time, such as black flashes. They are subtracted
            after the segment and frame maps, because the pre-pass runs before
            every frame or segment stage.
        source_start: Input-seek offset of a ``time_trim`` interval.

    Returns:
        The corresponding source timestamp, clamped inside the last segment.
        Without any segment or frame map the output timeline is treated as the
        source timeline, so an integrity check keeps running instead of
        dropping the comparison when a plan carries no explicit time map.
    """
    for timeline in reversed(frame_timelines):
        time = timeline.map_time(time)
    if segments:
        time = _map_through_segments(time, segments)
    if inserted_windows:
        time = _skip_inserted_time(time, inserted_windows)
    return source_start + time


def map_output_interval_to_source(
    start: float,
    end: float,
    segments: Sequence[Segment],
    *,
    frame_timelines: Sequence[FrameTimeline] = (),
    inserted_windows: Sequence[SolidWindow] = (),
    source_start: float = 0.0,
    output_fps: float = 0.0,
) -> tuple[float, float] | None:
    """Map one output interval back to its source span.

    With an exact frame map the interval is sampled by output frames, so a
    repeated source frame does not overstate the span. Repeated frames that
    land on one source frame still return it; inserted or past-plan frames are
    skipped as gaps.

    Args:
        start: Interval start in the rendered output, in seconds.
        end: Interval end in the rendered output, in seconds.
        segments: Segments in playback order with their speeds.
        frame_timelines: Exact frame maps in profile order.
        inserted_windows: Declared output-time stretches without source time.
        source_start: Input-seek offset of a ``time_trim`` interval.
        output_fps: Measured output frame rate used to enumerate frame centers.

    Returns:
        The mapped ``(start, end)`` source span, or ``None`` when the interval
        has no source frame.
    """
    if frame_timelines and output_fps > 0:
        mapped = _map_output_frames(
            start,
            end,
            segments,
            frame_timelines=frame_timelines,
            inserted_windows=inserted_windows,
            source_start=source_start,
            output_fps=output_fps,
        )
        return None if not mapped else (min(mapped), max(mapped))
    return _map_interval_edges(
        start,
        end,
        segments,
        frame_timelines=frame_timelines,
        inserted_windows=inserted_windows,
        source_start=source_start,
    )


def _map_interval_edges(
    start: float,
    end: float,
    segments: Sequence[Segment],
    *,
    frame_timelines: Sequence[FrameTimeline],
    inserted_windows: Sequence[SolidWindow],
    source_start: float,
) -> tuple[float, float] | None:
    """Map both interval edges and drop a span without source frames."""
    mapped = (
        map_output_time_to_source(
            edge,
            segments,
            frame_timelines=frame_timelines,
            inserted_windows=inserted_windows,
            source_start=source_start,
        )
        for edge in (start, end)
    )
    low, high = sorted(mapped)
    if high - low <= _TIME_EPSILON:
        return None
    return low, high


def _map_output_frames(
    start: float,
    end: float,
    segments: Sequence[Segment],
    *,
    frame_timelines: Sequence[FrameTimeline],
    inserted_windows: Sequence[SolidWindow],
    source_start: float,
    output_fps: float,
) -> list[float]:
    """Return the source timestamps of output frames overlapping an interval."""
    first = max(0, math.ceil(start * output_fps - _TIME_EPSILON))
    last = math.ceil(end * output_fps - _TIME_EPSILON) - 1
    total = segment_output_duration(segments)
    tolerance = 0.5 / max(output_fps, 1.0)
    mapped: list[float] = []
    for index in range(first, last + 1):
        time = (index + 0.5) / output_fps
        if any(window.start <= time <= window.end for window in inserted_windows):
            continue
        if segments and time > total + tolerance:
            continue
        mapped.append(
            map_output_time_to_source(
                time,
                segments,
                frame_timelines=frame_timelines,
                source_start=source_start,
            )
        )
    return mapped


def segment_output_duration(segments: Sequence[Segment]) -> float:
    """Return the rendered duration of a segment plan."""
    return sum((segment.end - segment.start) / segment.speed for segment in segments)


def output_frame_order(
    profile: QcProfile,
    segments: Sequence[Segment],
    source_fps: float | None,
    minimum: int,
) -> tuple[list[float], list[int]] | None:
    """Return exact output frame times and the source frame each one shows.

    Frames are counted per segment at the original source rate, so a mixed
    ``segment_speed`` plan keeps frame ordinals even when its average rate is
    not the rate of either segment. Each declared frame map is then applied in
    profile order; without one the checks keep their source-relative behavior.
    """
    if not profile.frame_timelines or minimum <= 0:
        return None
    rate = _source_rate(profile, source_fps)
    if rate <= 0:
        return None
    block = max((timeline.block for timeline in profile.frame_timelines), default=0)
    times, ids = _initial_frames(segments, rate, minimum + block + 2)
    for timeline in profile.frame_timelines:
        times, ids = _apply_timeline(times, ids, timeline)
    return times, ids


def _initial_frames(
    segments: Sequence[Segment],
    rate: float,
    count: int,
) -> tuple[list[float], list[int]]:
    """Build output frame times and ordinals before any frame timeline."""
    if not segments:
        return [index / rate for index in range(count)], list(range(count))
    times: list[float] = []
    ids: list[int] = []
    offset = 0.0
    for segment in segments:
        start = round(segment.start * rate)
        frames = max(0, round(segment.end * rate) - start)
        step = rate * segment.speed
        times.extend(offset + index / step for index in range(frames))
        ids.extend(range(start, start + frames))
        offset += frames / step
    return times, ids


def _apply_timeline(
    times: list[float],
    ids: list[int],
    timeline: FrameTimeline,
) -> tuple[list[float], list[int]]:
    """Apply one declared frame map in graph order: speed, drop, repeat."""
    if timeline.source_fps > 0:
        scale = timeline.source_fps / timeline.output_fps
        times = [time * scale for time in times]
    if timeline.drop_first:
        times, ids = times[1:], ids[1:]
    block = timeline.block
    if block:
        count = len(ids) // block * block
        times = times[:count]
        ids = [
            ids[(index // block) * block + timeline.frame_map[index % block]]
            for index in range(count)
        ]
    return times, ids


def _source_rate(profile: QcProfile, source_fps: float | None) -> float:
    """Return the probed original source rate, falling back to the timeline."""
    if source_fps is not None and source_fps > 0:
        return source_fps
    if profile.frame_timelines:
        return profile.frame_timelines[0].source_fps
    return 0.0


def _map_through_segments(time: float, segments: Sequence[Segment]) -> float:
    """Map one rendered segment-stage timestamp back to its input timeline."""
    offset = 0.0
    for index, segment in enumerate(segments):
        rendered_length = (segment.end - segment.start) / segment.speed
        if time < offset + rendered_length or index == len(segments) - 1:
            source_time = segment.start + max(0.0, time - offset) * segment.speed
            return min(max(source_time, segment.start), segment.end)
        offset += rendered_length
    return segments[-1].end


def _skip_inserted_time(time: float, windows: Sequence[SolidWindow]) -> float:
    """Subtract the declared inserted clip time that precedes ``time``.

    A timestamp inside an inserted window maps to the source time where the
    insertion began, so the window itself holds no source content.
    """
    return time - sum(max(0.0, min(time, window.end) - window.start) for window in windows)
