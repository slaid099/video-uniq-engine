"""Measured metric data shared by integrity QC checks."""

from __future__ import annotations

import math
from dataclasses import dataclass

__all__ = [
    "AudioMetrics",
    "EdgeDefects",
    "SignalStats",
    "VideoMetrics",
    "percentile",
]


def percentile(values: tuple[float, ...], rank: float) -> float:
    """Return a nearest-rank percentile of a non-empty sample."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(rank / 100.0 * len(ordered)) - 1))
    return ordered[index]


@dataclass(frozen=True)
class SignalStats:
    """Per-frame luma statistics collected by ``signalstats``.

    ``pts`` holds decoded output timestamps when FFmpeg reported them for every
    frame, so VFR timelines map each frame by its real presentation time.
    """

    yavg: tuple[float, ...]
    ydif: tuple[float, ...]
    pts: tuple[float, ...] = ()

    @property
    def p95_ydif(self) -> float:
        """Return the 95th percentile of frame-to-frame luma difference."""
        return percentile(self.ydif, 95.0)


@dataclass(frozen=True)
class VideoMetrics:
    """Combined picture measurements of one decoded video stream."""

    black: tuple[tuple[float, float], ...]
    freeze: tuple[tuple[float, float | None], ...]
    crop: tuple[int, int, int, int] | None
    stats: SignalStats


@dataclass(frozen=True)
class AudioMetrics:
    """Integrated loudness, peak and RMS of the first audio stream."""

    integrated_lufs: float | None
    peak_dbfs: float | None
    rms_dbfs: float | None


@dataclass(frozen=True)
class EdgeDefects:
    """Counts of sampled letterbox, pillarbox, corner and black frames."""

    letterbox: int
    pillarbox: int
    corners: int
    black: int
