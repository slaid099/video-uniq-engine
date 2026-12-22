"""Solid-color frame comparison for QC."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import frames
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import FrameTimeline, SolidWindow
from video_uniq_engine.schemas.result.models import QcCheck, Segment

__all__ = ["uniform_frame_check"]

_MIN_UNIFORM_FRAME_SIZE = 8
_BOUNDARY_EPSILON = 1e-6


def uniform_frame_check(
    source: MediaInfo,
    output: MediaInfo,
    segments: Sequence[Segment],
    windows: Sequence[SolidWindow] = (),
    *,
    ignore_gray: bool = False,
    frame_timelines: Sequence[FrameTimeline] = (),
    source_start: float = 0.0,
) -> tuple[QcCheck, tuple[float, ...]]:
    """Detect new runs of solid-color frames that the source did not have."""
    blocked = _precheck(output)
    if blocked is not None:
        return blocked
    sampled = _sample_pair(source, output)
    if sampled is None:
        return _uniform_warn(
            "frame sampling unavailable or returned no frames",
            "frame_sampling_unavailable",
        )
    source_categories = frames.classify_frames(sampled[0])
    output_categories = frames.classify_frames(sampled[1])
    new_flags = _new_defect_flags(
        output_categories,
        source_categories,
        segments,
        windows,
        ignore_gray=ignore_gray,
        frame_timelines=frame_timelines,
        source_start=source_start,
        source_fps=source.fps,
        output_fps=output.fps,
    )
    runs = frames.find_suspicious_runs(new_flags)
    timestamps = tuple(round(frames.sample_timestamp(index), 3) for index in runs)
    return _uniform_result(timestamps=timestamps, sampled=sampled[1].shape[0])


def _precheck(output: MediaInfo) -> tuple[QcCheck, tuple[float, ...]] | None:
    """Return a warning when the output is too small for a frame comparison."""
    if min(output.width, output.height) < _MIN_UNIFORM_FRAME_SIZE:
        return _uniform_warn(
            f"{output.width}x{output.height} output is too small for a solid-color comparison",
            "frame_too_small",
        )
    return None


def _sample_pair(
    source: MediaInfo,
    output: MediaInfo,
) -> tuple[NDArray[np.uint8], NDArray[np.uint8]] | None:
    """Sample source and output frames, or return ``None`` when sampling fails."""
    try:
        source_frames = frames.sample_frames(source.path)
        output_frames = frames.sample_frames(output.path)
    except EngineError:
        return None
    if source_frames.shape[0] == 0 or output_frames.shape[0] == 0:
        return None
    return source_frames, output_frames


def _uniform_warn(details: str, reason: str) -> tuple[QcCheck, tuple[float, ...]]:
    """Return a non-failing uniform-frames result with its machine-readable reason."""
    return QcCheck(name="uniform_frames", status="warn", reason=reason, details=details), ()


def _new_defect_flags(
    output_categories: Sequence[frozenset[str]],
    source_categories: Sequence[frozenset[str]],
    segments: Sequence[Segment],
    windows: Sequence[SolidWindow] = (),
    *,
    ignore_gray: bool = False,
    frame_timelines: Sequence[FrameTimeline] = (),
    source_start: float = 0.0,
    source_fps: float | None = None,
    output_fps: float = 0.0,
) -> list[bool]:
    """Compare each sampled output frame with its mapped source frame.

    ``ignore_gray`` drops the gray category from the comparison when the
    profile contains an active color effect. Desaturating a colored scene is a
    declared color transform, not a new solid-color defect; every other
    category still compares against the source. An explicit frame timeline is
    used instead of the segment map, so shuffled or dropped frames compare
    against the source frame they actually came from. A sample inside a
    declared inserted window, or past the mapped plan, is not a new defect.
    """
    new_flags: list[bool] = []
    ignored = frozenset({"gray"}) if ignore_gray else frozenset()
    for index, categories in enumerate(output_categories):
        source_time = frames.map_output_sample_to_source(
            frames.sample_timestamp(index),
            segments,
            frame_timelines=frame_timelines,
            inserted_windows=windows,
            source_start=source_start,
            source_fps=source_fps,
            output_fps=output_fps,
            limit_to_plan=False,
        )
        if source_time is None:
            new_flags.append(False)
            continue
        source_index = _source_index(source_time, len(source_categories))
        new_flags.append(bool((categories - source_categories[source_index]) - ignored))
    return new_flags


def _source_index(source_time: float, count: int) -> int:
    """Return the sampled source frame whose interval contains ``source_time``.

    A mapped source timestamp usually points at the first frame of a source
    frame, while sampled source frames stand for the middle of their own 0.5 s
    interval. The containing interval therefore starts at
    ``floor(source_time * SAMPLE_FPS)``; choosing the nearest center instead
    would put a frame that starts exactly on a boundary one interval early.
    The small epsilon absorbs float rounding at that boundary.
    """
    index = math.floor(source_time * frames.SAMPLE_FPS + _BOUNDARY_EPSILON)
    return min(count - 1, max(0, index))


def _uniform_result(
    *,
    timestamps: tuple[float, ...],
    sampled: int,
) -> tuple[QcCheck, tuple[float, ...]]:
    """Turn comparison evidence into a fail or pass result."""
    if timestamps:
        return (
            QcCheck(
                name="uniform_frames",
                status="fail",
                details=f"new solid-color scenes at {list(timestamps)}",
            ),
            timestamps,
        )
    return (
        QcCheck(
            name="uniform_frames",
            status="pass",
            details=f"no new solid-color scenes in {sampled} sampled frames",
        ),
        (),
    )
