"""Time-map-aware luma baselines and freeze planning for temporal QC."""

from __future__ import annotations

import math
from collections.abc import Sequence

from video_uniq_engine.qc import frames, metrics
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["expected_stats", "freeze_is_planned", "has_time_map"]

# A freeze interval mapped onto at most this many distinct source frames is a
# planned repeat/slow-down rather than a lost picture.
_PLANNED_FREEZE_FRAMES = 1.5
# FFmpeg prints pts_time with six decimals, so a frame boundary can land a few
# millionths of a frame below an integer; snap that rounding noise to the frame.
_FRAME_EPSILON = 1e-3


def has_time_map(profile: QcProfile, segments: Sequence[Segment]) -> bool:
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
            source_fps=source_fps,
            intentional_windows=profile.intentional_solid_windows,
        )
    except ValueError:
        return None
    return int(math.floor(source_time * source_fps + _FRAME_EPSILON))


def expected_stats(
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
    if not has_time_map(profile, segments):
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


def freeze_is_planned(
    interval: tuple[float, float | None],
    video: metrics.VideoMetrics,
    profile: QcProfile,
    segments: Sequence[Segment],
    source_fps: float,
    output_fps: float,
) -> bool:
    """Return whether a freeze interval maps to a planned repeated span."""
    if not has_time_map(profile, segments):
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
            source_fps=source_fps,
            intentional_windows=profile.intentional_solid_windows,
        )
        mapped_end = frames.map_output_time_to_source(
            end,
            segments,
            frame_timelines=profile.frame_timelines,
            source_start=profile.source_start,
            source_fps=source_fps,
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
