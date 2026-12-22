"""Exact output-to-input time maps for frame-aligned segment timelines."""

from __future__ import annotations

import math
from collections.abc import Sequence

from video_uniq_engine.schemas.qc.models import FrameTimeline
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["map_segment_time"]

_FRAME_SNAP = 1e-3
# Even a coarse input time base may not shift a frame boundary past this.
_MAX_FRAME_SNAP = 0.25


def _layout(
    segments: Sequence[Segment],
    grid_fps: float,
) -> tuple[list[tuple[float, int, int, float]], int]:
    """Return rendered offset, source frame base, count and speed per segment."""
    rows: list[tuple[float, int, int, float]] = []
    offset = 0.0
    total = 0
    for segment in segments:
        count = max(0, round((segment.end - segment.start) * grid_fps))
        if count == 0 or segment.speed <= 0:
            continue
        base = round(segment.start * grid_fps)
        rows.append((offset, base, count, segment.speed))
        offset += count / (grid_fps * segment.speed)
        total = max(total, base + count)
    return rows, total


def _snap_tolerance(time_base: float | None, grid_fps: float, row_index: int) -> float:
    """Return the PTS quantization snap tolerance in frames for one row.

    Each segment concat truncates timestamps to the input stream time base,
    so the error at row ``n`` can accumulate to roughly ``n + 1`` ticks.
    """
    if time_base is None or time_base <= 0:
        return _FRAME_SNAP
    ticks = time_base * grid_fps * (row_index + 1)
    return max(_FRAME_SNAP, min(_MAX_FRAME_SNAP, ticks))


def _grid_index(
    rows: Sequence[tuple[float, int, int, float]],
    grid_fps: float,
    time: float,
    total: int,
    time_base: float | None,
) -> int:
    """Return the source frame index at or before one segment-grid time."""
    if total <= 0 or not rows:
        return 0
    for row_index, (offset, base, count, speed) in enumerate(rows):
        snap = _snap_tolerance(time_base, grid_fps, row_index)
        local = (time - offset) * grid_fps * speed
        if local > count + snap:
            continue
        if local < -snap:
            return base
        nearest = round(local)
        frame = int(nearest) if abs(local - nearest) <= snap else math.floor(local)
        frame = min(max(frame, 0), count)
        if frame == count and base + count >= total:
            frame = count - 1
        return min(base + frame, total - 1)
    return total - 1


def _frame_time(
    rows: Sequence[tuple[float, int, int, float]],
    total: int,
    grid_fps: float,
    index: int,
) -> float:
    """Return the segment-grid presentation time of one source frame index."""
    if total <= 0 or not rows:
        return 0.0
    frame = min(max(index, 0), total - 1)
    for offset, base, count, speed in rows:
        if base <= frame < base + count:
            return offset + (frame - base) / (grid_fps * speed)
    offset, base, count, speed = rows[-1]
    return offset + max(0, min(count - 1, frame - base)) / (grid_fps * speed)


def map_segment_time(
    timeline: FrameTimeline,
    time: float,
    *,
    segments: Sequence[Segment],
    scale_before: float = 1.0,
    shift_before: int = 0,
) -> float:
    """Map output time through one frame-aligned segment timeline stage.

    ``scale_before`` and ``shift_before`` describe the output PTS grid of all
    earlier timeline stages: the stage input has timestamps
    ``T_seg(index + shift_before) / scale_before``. The stage output grid then
    scales by its own rate ratio and shifts its slots by one more input frame
    when ``drop_first`` is set.
    """
    if timeline.grid_fps is None or not segments:
        return timeline.map_time(time)
    rows, total = _layout(segments, timeline.grid_fps)
    if total <= 0:
        return timeline.map_time(time)
    scale = scale_before * (timeline.output_fps / timeline.source_fps)
    grid_index = _grid_index(
        rows,
        timeline.grid_fps,
        time * scale,
        total,
        timeline.grid_time_base,
    )
    drop = 1 if timeline.drop_first else 0
    slot = max(0, grid_index - shift_before - drop)
    if timeline.block and timeline.frame_map:
        slot = (slot // timeline.block) * timeline.block + timeline.frame_map[slot % timeline.block]
    input_slot = slot + drop
    mapped = _frame_time(rows, total, timeline.grid_fps, input_slot + shift_before)
    return mapped / scale_before
