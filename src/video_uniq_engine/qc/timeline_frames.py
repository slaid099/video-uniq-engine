"""Exact output frame schedules for QC time maps."""

from __future__ import annotations

from collections.abc import Sequence

from video_uniq_engine.schemas.qc.models import FrameTimeline, QcProfile
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["frame_schedule", "output_frame_order", "output_rate", "source_rate"]


def source_rate(source_fps: float | None, timelines: Sequence[FrameTimeline]) -> float:
    """Return the probed source rate, falling back to the first timeline."""
    if source_fps is not None and source_fps > 0:
        return source_fps
    if timelines:
        return timelines[0].source_fps
    return 0.0


def frame_schedule(
    timelines: Sequence[FrameTimeline],
    segments: Sequence[Segment],
    source_fps: float | None,
    minimum: int,
) -> tuple[list[float], list[int]] | None:
    """Return exact output frame times and the source frame each one shows.

    Frames are counted per segment at the original source rate, so a mixed
    ``segment_speed`` plan keeps frame ordinals even when its average rate is
    not the rate of either segment. Each declared frame map is then applied in
    profile order.
    """
    if minimum <= 0:
        return None
    rate = source_rate(source_fps, timelines)
    if rate <= 0:
        return None
    block = max((timeline.block for timeline in timelines), default=0)
    times, ids = _initial_frames(segments, rate, minimum + block + 2)
    for timeline in timelines:
        times, ids = _apply_timeline(times, ids, timeline)
    return times, ids


def output_frame_order(
    profile: QcProfile,
    segments: Sequence[Segment],
    source_fps: float | None,
    minimum: int,
) -> tuple[list[float], list[int]] | None:
    """Return exact output frame times and the source frame each one shows."""
    if not profile.frame_timelines or minimum <= 0:
        return None
    return frame_schedule(profile.frame_timelines, segments, source_fps, minimum)


def output_rate(profile: QcProfile) -> float | None:
    """Return the exact final rate planned by a timeline profile.

    An explicit rate wins. Without one, the last frame map already names the
    rate its stage produces, and the profile order keeps later maps last.
    Segment-only plans declare no frame map and are checked by their speed
    bounds instead.
    """
    if profile.expected_fps is not None:
        return profile.expected_fps
    if profile.frame_timelines:
        return profile.frame_timelines[-1].output_fps
    return None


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
        shift = times[1] - times[0] if len(times) > 1 else 0.0
        times, ids = [time - shift for time in times[1:]], ids[1:]
    block = timeline.block
    if block:
        count = len(ids) // block * block
        times = times[:count]
        ids = [
            ids[(index // block) * block + timeline.frame_map[index % block]]
            for index in range(count)
        ]
    return times, ids
