"""Sampled edge analysis: letterbox, pillarbox and empty dark corners."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import frames
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.metrics import EdgeDefects
from video_uniq_engine.schemas.qc.models import FrameTimeline, QcExpectations, SolidWindow
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["edge_defects"]

_DARK_LUMA = 20.0
_DARK_COVERAGE = 0.92
_CORNER_COVERAGE = 0.45
_EDGE_BLOCK = 8
_MIN_EDGE_FRAME = 16
_BARS_MIN_FRACTION = 0.03
_TOLERANCE = 0.05


def edge_defects(
    output: MediaInfo,
    windows: Sequence[SolidWindow],
    expect: QcExpectations | None,
    *,
    segments: Sequence[Segment] = (),
    frame_timelines: Sequence[FrameTimeline] = (),
) -> EdgeDefects | None:
    """Count letterbox, pillarbox, empty-corner and full-black sampled frames.

    Declared solid windows live in the pre-pass timeline, so each output
    sample timestamp is mapped back through downstream timelines and segments
    before the window mask is applied.
    """
    if min(output.width, output.height) < _MIN_EDGE_FRAME:
        return None
    try:
        sampled = frames.sample_frames(output.path)
    except EngineError:
        return None
    if sampled.shape[0] == 0:
        return None
    dark = _dark_mask(sampled)
    letterbox, pillarbox, corners, black = _scan_dark_frames(
        dark,
        windows,
        segments,
        frame_timelines,
    )
    if expect is not None and expect.black_frames:
        black = 0
    return EdgeDefects(letterbox, pillarbox, corners, black)


def _dark_mask(sampled: NDArray[np.uint8]) -> NDArray[np.bool_]:
    """Return the dark-pixel mask of sampled RGB frames."""
    luma = (
        0.299 * sampled[..., 0].astype(np.float32)
        + 0.587 * sampled[..., 1].astype(np.float32)
        + 0.114 * sampled[..., 2].astype(np.float32)
    )
    dark: NDArray[np.bool_] = np.asarray(luma <= _DARK_LUMA, dtype=np.bool_)
    return dark


def _scan_dark_frames(
    dark: NDArray[np.bool_],
    windows: Sequence[SolidWindow],
    segments: Sequence[Segment],
    frame_timelines: Sequence[FrameTimeline],
) -> tuple[int, int, int, int]:
    """Count letterbox, pillarbox, corner and full-black dark frames."""
    letterbox = pillarbox = corners = black = 0
    for index in range(dark.shape[0]):
        timestamp = frames.map_output_time_to_prepass(
            frames.sample_timestamp(index),
            segments,
            frame_timelines=frame_timelines,
        )
        if _in_window(timestamp, windows):
            continue
        frame = dark[index]
        if float(frame.mean()) >= 0.98:
            black += 1
            continue
        top = _band_fraction(frame, axis=0, from_start=True)
        bottom = _band_fraction(frame, axis=0, from_start=False)
        left = _band_fraction(frame, axis=1, from_start=True)
        right = _band_fraction(frame, axis=1, from_start=False)
        has_letter = max(top, bottom) >= _BARS_MIN_FRACTION
        has_pillar = max(left, right) >= _BARS_MIN_FRACTION
        if has_letter and not has_pillar:
            letterbox += 1
        elif has_pillar and not has_letter:
            pillarbox += 1
        elif has_letter and has_pillar:
            letterbox += 1
            pillarbox += 1
        if _empty_corners(frame) and not has_letter and not has_pillar:
            corners += 1
    return letterbox, pillarbox, corners, black


def _band_fraction(dark: NDArray[np.bool_], *, axis: int, from_start: bool) -> float:
    """Return the dark border band width as a fraction of one dimension."""
    coverage = dark.mean(axis=1 - axis) if axis == 0 else dark.mean(axis=0)
    lines = coverage if from_start else coverage[::-1]
    count = 0
    for value in lines:
        if value < _DARK_COVERAGE:
            break
        count += 1
    return count / max(1, len(lines))


def _empty_corners(dark: NDArray[np.bool_]) -> bool:
    """Detect four dark corner blocks with non-dark mid-edges."""
    height, width = dark.shape
    block = min(_EDGE_BLOCK, height // 3, width // 3)
    if block < 2:
        return False
    blocks = (
        dark[:block, :block],
        dark[:block, -block:],
        dark[-block:, :block],
        dark[-block:, -block:],
    )
    if any(float(item.mean()) < _CORNER_COVERAGE for item in blocks):
        return False
    middle_y, middle_x = height // 2, width // 2
    mid_blocks = (
        dark[:block, middle_x - block // 2 : middle_x + block // 2 + 1],
        dark[-block:, middle_x - block // 2 : middle_x + block // 2 + 1],
        dark[middle_y - block // 2 : middle_y + block // 2 + 1, :block],
        dark[middle_y - block // 2 : middle_y + block // 2 + 1, -block:],
    )
    return all(float(item.mean()) < 0.5 for item in mid_blocks)


def _in_window(timestamp: float, windows: Sequence[SolidWindow]) -> bool:
    """Return whether a sampled timestamp falls inside a declared window."""
    return any(
        window.start - _TOLERANCE <= timestamp <= window.end + _TOLERANCE for window in windows
    )
