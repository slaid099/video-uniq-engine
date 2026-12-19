"""Measured metric data shared by objective QC checks."""

from __future__ import annotations

import math
from dataclasses import dataclass

__all__ = [
    "AudioMetrics",
    "EdgeDefects",
    "FaceDetection",
    "FaceMetrics",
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
    """Per-frame luma statistics collected by ``signalstats``."""

    yavg: tuple[float, ...]
    ydif: tuple[float, ...]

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
class FaceDetection:
    """One detected face box in frame pixels with detector confidence."""

    x: int
    y: int
    width: int
    height: int
    confidence: float


@dataclass(frozen=True)
class FaceMetrics:
    """Face-preservation measurement between a source and a rendered output."""

    status: str
    reason: str | None
    no_faces: bool
    error: str | None
    frames_compared: int
    source_faces: int
    output_faces: int
    source_mean_confidence: float | None
    output_mean_confidence: float | None
    matched_regions: int
    crop_ssim_mean: float | None
    crop_ssim_min: float | None
    crop_psnr_mean: float | None
    crop_psnr_min: float | None


@dataclass(frozen=True)
class EdgeDefects:
    """Counts of sampled letterbox, pillarbox, corner and black frames."""

    letterbox: int
    pillarbox: int
    corners: int
    black: int
