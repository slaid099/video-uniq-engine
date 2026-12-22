"""Solid-color frame comparison for QC."""

from __future__ import annotations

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
    blocked = _precheck(output, segments, frame_timelines, windows)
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
    new_flags, unknown = _new_defect_flags(
        output_categories,
        source_categories,
        segments,
        ignore_gray=ignore_gray,
        frame_timelines=frame_timelines,
        source_start=source_start,
        source_fps=source.nominal_fps,
        windows=windows,
    )
    runs = frames.find_suspicious_runs(
        frames.mask_intentional_windows(
            new_flags,
            windows,
            output.fps,
            segments=segments,
            frame_timelines=frame_timelines,
        )
    )
    timestamps = tuple(round(frames.sample_timestamp(index), 3) for index in runs)
    return _uniform_result(
        timestamps=timestamps,
        unknown=unknown,
        sampled=sampled[1].shape[0],
    )


def _precheck(
    output: MediaInfo,
    segments: Sequence[Segment],
    frame_timelines: Sequence[FrameTimeline],
    windows: Sequence[SolidWindow],
) -> tuple[QcCheck, tuple[float, ...]] | None:
    """Return a warning when the timeline or frame size cannot be compared."""
    if not segments and not frame_timelines and not windows:
        return _uniform_warn(
            "no timeline mapping for source frame comparison",
            "source_frame_unmapped",
        )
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
    *,
    ignore_gray: bool = False,
    frame_timelines: Sequence[FrameTimeline] = (),
    source_start: float = 0.0,
    source_fps: float | None = None,
    windows: Sequence[SolidWindow] = (),
) -> tuple[list[bool], int]:
    """Compare each sampled output frame with its mapped source frame.

    ``ignore_gray`` drops the gray category from the comparison when the
    profile contains an active color effect. Desaturating a colored scene is a
    declared color transform, not a new solid-color defect; every other
    category still compares against the source. An explicit frame timeline is
    used instead of the segment map, so shuffled or dropped frames compare
    against the source frame they actually came from. Both sides use centered
    sampling timestamps and the containing source sample interval.
    """
    new_flags: list[bool] = []
    unknown = 0
    ignored = frozenset({"gray"}) if ignore_gray else frozenset()
    for index, categories in enumerate(output_categories):
        source_time = frames.map_output_time_to_source(
            frames.sample_timestamp(index),
            segments,
            frame_timelines=frame_timelines,
            source_start=source_start,
            source_fps=source_fps,
            intentional_windows=windows,
        )
        source_index = int(source_time * frames.SAMPLE_FPS + 1e-9)
        if source_index < 0 or source_index >= len(source_categories):
            unknown += 1
            new_flags.append(False)
            continue
        new_flags.append(bool((categories - source_categories[source_index]) - ignored))
    return new_flags, unknown


def _uniform_result(
    *,
    timestamps: tuple[float, ...],
    unknown: int,
    sampled: int,
) -> tuple[QcCheck, tuple[float, ...]]:
    """Turn comparison evidence into a fail, warn or pass result."""
    if timestamps:
        return (
            QcCheck(
                name="uniform_frames",
                status="fail",
                details=f"new solid-color scenes at {list(timestamps)}",
            ),
            timestamps,
        )
    if unknown:
        return (
            QcCheck(
                name="uniform_frames",
                status="warn",
                reason="source_frame_unmapped",
                details=f"{unknown} sampled frames had no reliable source match",
            ),
            (),
        )
    return (
        QcCheck(
            name="uniform_frames",
            status="pass",
            details=f"no new solid-color scenes in {sampled} sampled frames",
        ),
        (),
    )
