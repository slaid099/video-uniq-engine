"""Deterministic frame sampling, classification and timeline mapping for QC."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.qc.models import FrameTimeline, SolidWindow
from video_uniq_engine.schemas.result.models import Segment
from video_uniq_engine.utils import ffmpeg

__all__ = [
    "SAMPLE_FPS",
    "SAMPLE_SIZE",
    "classify_frames",
    "find_suspicious_runs",
    "map_output_interval_to_source",
    "map_output_time_to_source",
    "mask_intentional_windows",
    "sample_frames",
    "sample_timestamp",
]

SAMPLE_FPS = 2.0
SAMPLE_SIZE = 64
_FRAME_BYTES = SAMPLE_SIZE * SAMPLE_SIZE * 3
_TIME_EPSILON = 1e-9
_DEFECT_THRESHOLDS: dict[str, float] = {
    "green": 0.95,
    "magenta": 0.95,
    "gray": 0.98,
    "black": 0.98,
}


def sample_timestamp(index: int) -> float:
    """Return the content timestamp of one sampled frame.

    The frame-rate filter keeps the frame nearest the middle of each
    ``1 / SAMPLE_FPS`` interval, so the index alone is a quarter second early.
    """
    return (index + 0.5) / SAMPLE_FPS


def classify_frames(frames: NDArray[np.uint8]) -> list[frozenset[str]]:
    """Classify sampled RGB frames into solid-color categories.

    Args:
        frames: Array shaped ``(n, 64, 64, 3)`` with RGB24 samples.

    Returns:
        One set of matching categories per frame. Categories are ``green``,
        ``magenta``, ``gray`` and ``black``; an ordinary frame gets an empty set.

    Raises:
        ValueError: When the array does not have the expected shape.
    """
    if frames.ndim != 4 or frames.shape[1:] != (SAMPLE_SIZE, SAMPLE_SIZE, 3):
        raise ValueError("frames must have shape (n, 64, 64, 3)")
    pixels = frames.astype(np.float32)
    red = pixels[..., 0]
    green = pixels[..., 1]
    blue = pixels[..., 2]
    spread = pixels.max(axis=-1) - pixels.min(axis=-1)
    luma = 0.299 * red + 0.587 * green + 0.114 * blue
    masks = {
        "green": (green >= 100.0) & (green - red >= 40.0) & (green - blue >= 40.0),
        "magenta": (red >= 100.0) & (blue >= 100.0) & (np.minimum(red, blue) - green >= 40.0),
        "gray": (spread <= 10.0) & (luma > 16.0),
        "black": luma <= 16.0,
    }
    categories: list[frozenset[str]] = []
    for index in range(frames.shape[0]):
        matched = {
            name
            for name, mask in masks.items()
            if float(mask[index].mean()) >= _DEFECT_THRESHOLDS[name]
        }
        categories.append(frozenset(matched))
    return categories


def find_suspicious_runs(flags: Sequence[bool]) -> list[int]:
    """Return start indices of runs with at least two adjacent suspicious frames."""
    runs: list[int] = []
    start: int | None = None
    for index, flag in enumerate(flags):
        if flag and start is None:
            start = index
        elif not flag and start is not None:
            if index - start >= 2:
                runs.append(start)
            start = None
    if start is not None and len(flags) - start >= 2:
        runs.append(start)
    return runs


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
) -> tuple[float, float] | None:
    """Map one output interval back to its source span.

    Both edges use the same centered timeline chain as
    :func:`map_output_time_to_source`: reversed frame maps, then the segment
    plan, then inserted solid windows and the input-seek offset. An interval
    that collapses to one source timestamp lies inside inserted content or
    past the mapped plan, so it holds no source frame and ``None`` tells the
    caller to treat it as an unmapped gap rather than a defect.

    Args:
        start: Interval start in the rendered output, in seconds.
        end: Interval end in the rendered output, in seconds.
        segments: Segments in playback order with their speeds.
        frame_timelines: Exact frame maps in profile order.
        inserted_windows: Declared output-time stretches without source time.
        source_start: Input-seek offset of a ``time_trim`` interval.

    Returns:
        The mapped ``(start, end)`` source span, or ``None`` when the interval
        has no source frame.
    """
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


def _skip_inserted_time(time: float, windows: Sequence[SolidWindow]) -> float:
    """Subtract the declared inserted clip time that precedes ``time``.

    A timestamp inside an inserted window maps to the source time where the
    insertion began, so the window itself holds no source content.
    """
    return time - sum(max(0.0, min(time, window.end) - window.start) for window in windows)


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


def mask_intentional_windows(
    flags: Sequence[bool],
    windows: Sequence[SolidWindow],
    output_fps: float,
) -> list[bool]:
    """Clear solid-frame flags covered by declared intentional windows.

    The frame-rate filter samples the frame nearest the middle of each 0.5 s
    interval, so the flag index alone is a quarter second earlier than the
    content it represents. A window explains a sampled frame when that middle
    timestamp falls inside it, allowing for frame rounding on both edges.
    """
    masked = list(flags)
    if not windows:
        return masked
    tolerance = 1.5 / max(output_fps, 1.0)
    for index, flag in enumerate(masked):
        if not flag:
            continue
        timestamp = sample_timestamp(index)
        if any(
            window.start - tolerance <= timestamp <= window.end + tolerance for window in windows
        ):
            masked[index] = False
    return masked


def sample_frames(path: Path) -> NDArray[np.uint8]:
    """Decode a 2 fps, 64x64 RGB24 sample of one video as a NumPy array."""
    completed = ffmpeg.run_ffmpeg(
        [
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-an",
            "-sn",
            "-dn",
            "-vf",
            f"fps={SAMPLE_FPS:g},scale={SAMPLE_SIZE}:{SAMPLE_SIZE}:flags=bilinear,format=rgb24",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
    )
    raw = completed.stdout
    if not raw:
        return np.empty((0, SAMPLE_SIZE, SAMPLE_SIZE, 3), dtype=np.uint8)
    if len(raw) % _FRAME_BYTES != 0:
        raise EngineError("qc_error", "sampled frame stream has an unexpected size")
    frames = np.frombuffer(raw, dtype=np.uint8)
    return frames.reshape(-1, SAMPLE_SIZE, SAMPLE_SIZE, 3)
