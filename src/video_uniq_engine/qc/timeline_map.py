"""Exact output-to-source time and frame mapping for QC checks."""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Sequence

from video_uniq_engine.qc.timeline_frames import frame_schedule, source_rate
from video_uniq_engine.schemas.qc.models import FrameTimeline, SolidWindow
from video_uniq_engine.schemas.result.models import Segment

__all__ = [
    "map_output_interval_to_source",
    "map_output_sample_to_source",
    "map_output_time_to_source",
    "segment_output_duration",
]

_TIME_EPSILON = 1e-6


def map_output_time_to_source(
    time: float,
    segments: Sequence[Segment],
    *,
    frame_timelines: Sequence[FrameTimeline] = (),
    inserted_windows: Sequence[SolidWindow] = (),
    source_start: float = 0.0,
    source_fps: float | None = None,
    output_fps: float = 0.0,
) -> float:
    """Map a timestamp in the rendered timeline back to the source timeline.

    Args:
        time: Timestamp in the rendered output, in seconds.
        segments: Segments in playback order with their speeds.
        frame_timelines: Exact frame maps in profile order.
        inserted_windows: Pre-pass output stretches without source time.
        source_start: Input-seek offset of a ``time_trim`` interval.
        source_fps: Original source rate used to enumerate segment frames.
        output_fps: Measured final rate used to bound the output schedule.

    Returns:
        The corresponding source timestamp, clamped inside the last segment.
    """
    prepass = _prepass_time(
        time,
        segments,
        frame_timelines,
        source_fps,
        output_fps,
    )
    if prepass is None:
        prepass = _through_segments(_reverse_timelines(time, frame_timelines), segments)
    return source_start + _skip_inserted_time(prepass, inserted_windows)


def map_output_sample_to_source(
    time: float,
    segments: Sequence[Segment],
    *,
    frame_timelines: Sequence[FrameTimeline] = (),
    inserted_windows: Sequence[SolidWindow] = (),
    source_start: float = 0.0,
    source_fps: float | None = None,
    output_fps: float = 0.0,
    limit_to_plan: bool = True,
) -> float | None:
    """Map one sampled output timestamp, or return ``None`` for a gap.

    ``None`` means inserted content or time past the mapped plan, so the
    sample cannot become a new integrity defect on its own. A comparison that
    intentionally keeps looking past the plan passes ``limit_to_plan=False``.
    """
    prepass = (
        _planned_prepass(time, segments, frame_timelines, source_fps, output_fps)
        if limit_to_plan
        else _prepass_time(time, segments, frame_timelines, source_fps, output_fps)
    )
    if prepass is None and not limit_to_plan:
        prepass = _through_segments(_reverse_timelines(time, frame_timelines), segments)
    if prepass is None or _in_window(prepass, inserted_windows):
        return None
    return source_start + _skip_inserted_time(prepass, inserted_windows)


def map_output_interval_to_source(
    start: float,
    end: float,
    segments: Sequence[Segment],
    *,
    frame_timelines: Sequence[FrameTimeline] = (),
    inserted_windows: Sequence[SolidWindow] = (),
    source_start: float = 0.0,
    output_fps: float = 0.0,
    source_fps: float | None = None,
) -> tuple[float, float] | None:
    """Map one output interval back to its source span.

    With an exact frame map, a retimed segment plan, or a declared inserted
    window at a known rate, the interval is sampled by output frames. Repeated
    frames therefore keep the source frames they really show, while inserted
    frames are skipped.

    Returns:
        The mapped ``(start, end)`` source span, where ``end`` is the end of
        the last mapped source frame, or ``None`` when the interval has no
        source frame.
    """
    window_schedule = bool(inserted_windows) and output_fps > 0 and source_fps is not None
    if frame_timelines or (segments and output_fps > 0) or window_schedule:
        mapped, frame_duration = _map_output_frames(
            start,
            end,
            segments,
            frame_timelines=frame_timelines,
            inserted_windows=inserted_windows,
            source_start=source_start,
            source_fps=source_fps,
            output_fps=output_fps,
        )
        if not mapped:
            return None
        return min(mapped), max(mapped) + frame_duration
    return _map_interval_edges(
        start,
        end,
        segments,
        frame_timelines=frame_timelines,
        inserted_windows=inserted_windows,
        source_start=source_start,
        source_fps=source_fps,
        output_fps=output_fps,
    )


def _map_interval_edges(
    start: float,
    end: float,
    segments: Sequence[Segment],
    *,
    frame_timelines: Sequence[FrameTimeline],
    inserted_windows: Sequence[SolidWindow],
    source_start: float,
    source_fps: float | None,
    output_fps: float,
) -> tuple[float, float] | None:
    """Map both interval edges and drop a span without source frames."""
    edges: list[float] = []
    for time in (start, end):
        prepass = _prepass_time(time, segments, frame_timelines, source_fps, output_fps)
        if prepass is None:
            return None
        edges.append(source_start + _skip_inserted_time(prepass, inserted_windows))
    low, high = sorted(edges)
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
    source_fps: float | None,
    output_fps: float,
) -> tuple[list[float], float]:
    """Return mapped frame starts and the duration of one source frame."""
    rate = source_rate(source_fps, frame_timelines)
    final_rate = _final_rate(frame_timelines, output_fps)
    if rate <= 0 or final_rate <= 0:
        return [], 0.0
    minimum = math.ceil((end + _TIME_EPSILON) * final_rate) + 2
    schedule = frame_schedule(frame_timelines, segments, source_fps, minimum)
    if schedule is None or not schedule[0]:
        return [], 0.0
    times, ids = schedule
    if start > times[-1] + 1.5 / final_rate:
        return [], 0.0
    mapped: list[float] = []
    for index, time in enumerate(times):
        if time < start - _TIME_EPSILON:
            continue
        if time >= end - _TIME_EPSILON:
            break
        prepass = ids[index] / rate
        if _in_window(prepass, inserted_windows):
            continue
        mapped.append(source_start + _skip_inserted_time(prepass, inserted_windows))
    return mapped, 1.0 / rate


def _planned_prepass(
    time: float,
    segments: Sequence[Segment],
    frame_timelines: Sequence[FrameTimeline],
    source_fps: float | None,
    output_fps: float,
) -> float | None:
    """Return a mapped pre-pass timestamp, or ``None`` outside the plan."""
    if segments and not frame_timelines:
        total = segment_output_duration(segments)
        if time > total + 1.5 / max(output_fps, 1.0):
            return None
    return _prepass_time(time, segments, frame_timelines, source_fps, output_fps)


def _prepass_time(
    time: float,
    segments: Sequence[Segment],
    frame_timelines: Sequence[FrameTimeline],
    source_fps: float | None,
    output_fps: float,
) -> float | None:
    """Map one output timestamp to the coordinate entering the pre-pass output."""
    if segments and frame_timelines:
        return _schedule_prepass(time, segments, frame_timelines, source_fps, output_fps)
    return _through_segments(_reverse_timelines(time, frame_timelines), segments)


def _schedule_prepass(
    time: float,
    segments: Sequence[Segment],
    frame_timelines: Sequence[FrameTimeline],
    source_fps: float | None,
    output_fps: float,
) -> float | None:
    """Find the shown source frame from the exact output frame schedule."""
    rate = source_rate(source_fps, frame_timelines)
    final_rate = _final_rate(frame_timelines, output_fps)
    if rate <= 0 or final_rate <= 0:
        return None
    minimum = math.ceil((time + _TIME_EPSILON) * final_rate) + 2
    schedule = frame_schedule(frame_timelines, segments, source_fps, minimum)
    if schedule is None or not schedule[0]:
        return None
    times, ids = schedule
    if time > times[-1] + 1.5 / final_rate:
        return None
    index = max(0, bisect_right(times, time + _TIME_EPSILON) - 1)
    return ids[min(index, len(ids) - 1)] / rate


def _final_rate(timelines: Sequence[FrameTimeline], output_fps: float) -> float:
    """Return the measured final rate, falling back to the last timeline."""
    if output_fps > 0:
        return output_fps
    return timelines[-1].output_fps if timelines else 0.0


def _reverse_timelines(time: float, timelines: Sequence[FrameTimeline]) -> float:
    """Apply every declared frame map in reverse profile order."""
    for timeline in reversed(timelines):
        time = timeline.map_time(time)
    return time


def _in_window(time: float, windows: Sequence[SolidWindow]) -> bool:
    """Return whether a pre-pass timestamp belongs to an inserted clip."""
    return any(
        window.start - _TIME_EPSILON <= time < window.end - _TIME_EPSILON for window in windows
    )


def segment_output_duration(segments: Sequence[Segment]) -> float:
    """Return the rendered duration of a segment plan."""
    return sum((segment.end - segment.start) / segment.speed for segment in segments)


def _through_segments(time: float, segments: Sequence[Segment]) -> float:
    """Map one rendered timestamp back through the segment plan, if any."""
    return _map_through_segments(time, segments) if segments else time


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
    """Subtract the declared inserted clip time that precedes ``time``."""
    return time - sum(max(0.0, min(time, window.end) - window.start) for window in windows)
