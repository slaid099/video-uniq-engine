"""Deterministic frame sampling, classification and timeline mapping for QC."""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc.segment_grid import map_segment_time
from video_uniq_engine.schemas.qc.models import FrameTimeline, SolidWindow
from video_uniq_engine.schemas.result.models import Segment
from video_uniq_engine.utils import ffmpeg

__all__ = [
    "SAMPLE_FPS",
    "SAMPLE_SIZE",
    "classify_frames",
    "find_suspicious_runs",
    "map_output_time_to_prepass",
    "map_output_time_to_source",
    "mask_intentional_windows",
    "sample_frames",
    "sample_timestamp",
]

SAMPLE_FPS = 2.0
SAMPLE_SIZE = 64
_FRAME_BYTES = SAMPLE_SIZE * SAMPLE_SIZE * 3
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


def map_output_time_to_prepass(
    time: float,
    segments: Sequence[Segment] = (),
    *,
    frame_timelines: Sequence[FrameTimeline] = (),
) -> float:
    """Map output time back to the prepass-output timeline.

    Inserted ``intentional_solid_windows`` live in the pre-pass output
    timeline. Downstream frame timelines and segment maps must be inverted
    before an output timestamp or interval can be compared with those
    windows.
    """
    for timeline, scale_before, shift_before in reversed(_timeline_bases(frame_timelines)):
        if timeline.input_grid == "segment" and segments:
            time = map_segment_time(
                timeline,
                time,
                segments=segments,
                scale_before=scale_before,
                shift_before=shift_before,
            )
        else:
            time = timeline.map_time(time)
    if segments:
        time = _map_through_segments(time, segments)
    return time


def _timeline_bases(
    frame_timelines: Sequence[FrameTimeline],
) -> list[tuple[FrameTimeline, float, int]]:
    """Return each timeline with the scale and shift of its input PTS grid."""
    bases: list[tuple[FrameTimeline, float, int]] = []
    scale = 1.0
    shift = 0
    for timeline in frame_timelines:
        bases.append((timeline, scale, shift))
        scale *= timeline.output_fps / timeline.source_fps
        if timeline.drop_first:
            shift += 1
    return bases


def map_output_time_to_source(
    time: float,
    segments: Sequence[Segment],
    *,
    frame_timelines: Sequence[FrameTimeline] = (),
    source_start: float = 0.0,
    source_fps: float | None = None,
    intentional_windows: Sequence[SolidWindow] = (),
) -> float:
    """Map a timestamp in the rendered timeline back to the source timeline.

    Args:
        time: Timestamp in the rendered output, in seconds.
        segments: Segments in playback order with their speeds.
        frame_timelines: Exact frame maps in profile order. They are applied
            in reverse, because each map turns its output time into the time
            its own stage received.
        source_start: Input-seek offset of a ``time_trim`` interval.
        source_fps: Source frame rate used to align a fractional input seek
            with the first source frame FFmpeg actually selects. Without it
            the raw offset is kept.
        intentional_windows: Inserted prepass-output windows that do not
            advance the source timeline, such as micro-cut black flashes.

    Returns:
        The corresponding source timestamp, clamped inside the last segment.

    Raises:
        ValueError: When no segment map, frame map, window or other time map
            is available.
    """
    if not segments and not frame_timelines and not intentional_windows and source_start <= 0:
        raise ValueError("segments must not be empty")
    time = map_output_time_to_prepass(
        time,
        segments,
        frame_timelines=frame_timelines,
    )
    time = _subtract_windows(time, intentional_windows)
    return _seek_offset(source_start, source_fps) + time


def _seek_offset(source_start: float, source_fps: float | None) -> float:
    """Return the source timestamp FFmpeg's input seek selects first.

    An input ``-ss`` picks the first source frame at or after the requested
    timestamp. A fractional offset such as ``0.15`` at 30 fps therefore starts
    at frame five, not at an unaligned ``0.15`` source time. The normalized
    output timeline starts at zero (or one frame later when audio anchors the
    container), so the offset must be that frame boundary.
    """
    if source_start <= 0 or source_fps is None or source_fps <= 0:
        return source_start
    frame = math.ceil(source_start * source_fps - 1e-6)
    return max(0, frame) / source_fps


def _subtract_windows(time: float, windows: Sequence[SolidWindow]) -> float:
    """Remove declared inserted time before the mapped timestamp."""
    inserted = sum(max(0.0, min(time, window.end) - window.start) for window in windows)
    return max(0.0, time - inserted)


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
    *,
    segments: Sequence[Segment] = (),
    frame_timelines: Sequence[FrameTimeline] = (),
) -> list[bool]:
    """Clear solid-frame flags covered by declared intentional windows.

    The frame-rate filter samples the frame nearest the middle of each 0.5 s
    interval, so the flag index alone is a quarter second earlier than the
    content it represents. Each output sample timestamp is mapped back to the
    pre-pass timeline where the windows were declared. A window explains a
    sampled frame when that middle timestamp falls inside it, allowing for
    frame rounding on both edges.
    """
    masked = list(flags)
    if not windows:
        return masked
    tolerance = 1.5 / max(output_fps, 1.0)
    for index, flag in enumerate(masked):
        if not flag:
            continue
        timestamp = map_output_time_to_prepass(
            sample_timestamp(index),
            segments,
            frame_timelines=frame_timelines,
        )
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
