"""Probed media metadata shared by probe, render and QC."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

__all__ = ["MediaInfo"]


@dataclass(frozen=True)
class MediaInfo:
    """Relevant streams and timing of one media file."""

    path: Path
    duration: float
    width: int
    height: int
    fps: float
    nominal_fps: float
    video_duration: float | None
    audio_duration: float | None
    video_streams: int
    audio_streams: int
    other_streams: int
    pix_fmt: str | None = None
    color_range: str | None = None
    colorspace: str | None = None
    frame_count: int | None = None

    @property
    def has_audio(self) -> bool:
        """Whether the file contains at least one audio stream."""
        return self.audio_streams > 0

    @property
    def timeline_duration(self) -> float:
        """Duration processed by the effect: video stream when it is known."""
        if self.video_duration is not None and self.video_duration > 0:
            return self.video_duration
        return self.duration
