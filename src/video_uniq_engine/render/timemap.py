"""Stable digest of the planning time map.

The digest covers every piece of timing evidence that makes a render
reproducible: the input interval, the segment map and each exact frame
timeline in profile order. Two identical requests must produce the same digest;
a changed speed, trim or shuffle mapping must change it.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence

from video_uniq_engine.schemas.qc.models import FrameTimeline
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["last_frame_map", "segment_grid_fps", "time_map_digest"]


def segment_grid_fps(
    segments: Sequence[Segment] | None,
    source_fps: float,
) -> float | None:
    """Return ``source_fps`` when segments cover the timeline frame-aligned."""
    if not segments or source_fps <= 0:
        return None
    cursor = 0.0
    for segment in segments:
        if not math.isclose(segment.start, cursor, rel_tol=0.0, abs_tol=1e-9):
            return None
        start_frame = segment.start * source_fps
        end_frame = segment.end * source_fps
        if abs(start_frame - round(start_frame)) > 1e-6:
            return None
        if abs(end_frame - round(end_frame)) > 1e-6:
            return None
        cursor = segment.end
    return source_fps if cursor > 0 else None


def last_frame_map(timelines: Sequence[FrameTimeline]) -> tuple[int, ...] | None:
    """Return the frame map of the last repeating timeline in profile order."""
    return next(
        (timeline.frame_map for timeline in reversed(timelines) if timeline.frame_map),
        None,
    )


def time_map_digest(
    timelines: Sequence[FrameTimeline],
    segments: Sequence[Segment] | None,
    source_start: float,
) -> str | None:
    """Return the stable digest of the exact output-to-source time map."""
    if not timelines and segments is None and source_start <= 0:
        return None
    payload: dict[str, object] = {
        "source_start": source_start,
        "segments": [[segment.start, segment.end, segment.speed] for segment in segments or ()],
        "timelines": [
            {
                "source_fps": timeline.source_fps,
                "output_fps": timeline.output_fps,
                "drop_first": timeline.drop_first,
                "block": timeline.block,
                "frame_map": list(timeline.frame_map),
                "input_grid": timeline.input_grid,
                "grid_fps": timeline.grid_fps,
            }
            for timeline in timelines
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
