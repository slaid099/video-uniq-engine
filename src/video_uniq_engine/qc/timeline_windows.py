"""Frame-aware lookup and removal of declared inserted clip windows."""

from __future__ import annotations

import math
from collections.abc import Sequence

from video_uniq_engine.schemas.qc.models import SolidWindow

__all__ = ["in_inserted_window", "skip_inserted_time"]

_EPSILON = 1e-6
# Inserted clips are cut in whole frames, so a declared window can overhang
# its exact bounds by up to one frame and a sample on the next frame boundary.
_GUARD_FRAMES = 1.5


def in_inserted_window(time: float, windows: Sequence[SolidWindow], rate: float) -> bool:
    """Return whether a pre-pass timestamp belongs to an inserted clip.

    A declared window is exact in the render plan, while the clip itself is
    cut in whole frames. The guard covers frame rounding on both edges and the
    next frame boundary after the declared end.
    """
    guard = _guard(rate)
    return any(window.start - guard <= time < window.end + guard - _EPSILON for window in windows)


def skip_inserted_time(
    time: float,
    windows: Sequence[SolidWindow],
    rate: float = 0.0,
) -> float:
    """Subtract inserted clip time preceding ``time``, quantized to frames."""
    return time - sum(_overlap(time, window, rate) for window in windows)


def _overlap(time: float, window: SolidWindow, rate: float) -> float:
    """Return how much inserted time precedes ``time`` in one window."""
    duration = _duration(window, rate)
    if time <= window.start:
        return 0.0
    if time >= window.end + _guard(rate):
        return duration
    return min(time - window.start, duration)


def _duration(window: SolidWindow, rate: float) -> float:
    """Return the declared window length rounded up to source frames."""
    duration = window.end - window.start
    if rate <= 0:
        return duration
    return math.ceil(duration * rate - _EPSILON) / rate


def _guard(rate: float) -> float:
    """Return the frame-rounding guard around an inserted window."""
    return _GUARD_FRAMES / rate if rate > 0 else _EPSILON
