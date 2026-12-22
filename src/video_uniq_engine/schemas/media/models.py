"""Probed media metadata shared by probe, render and QC."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

__all__ = ["AudioInfo", "MediaInfo"]


@dataclass(frozen=True)
class AudioInfo:
    """Relevant streams and timing of one pure audio file."""

    path: Path
    duration: float
    sample_rate: int | None
    channels: int | None
    channel_layout: str | None
    audio_streams: int = 1

    @property
    def has_audio(self) -> bool:
        """Whether the file contains at least one audio stream."""
        return self.audio_streams > 0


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
    color_primaries: str | None = None
    color_transfer: str | None = None
    field_order: str | None = None
    rotation: int = 0
    frame_count: int | None = None
    video_time_base: float | None = None
    audio_sample_rate: int | None = None
    audio_channels: int | None = None
    audio_channel_layout: str | None = None
    size_bytes: int | None = None
    video_bit_rate_bps: int | None = None
    audio_bit_rate_bps: int | None = None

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

    @property
    def display_width(self) -> int:
        """Frame width after FFmpeg applies the display-matrix rotation."""
        return self.height if self.rotation % 180 == 90 else self.width

    @property
    def display_height(self) -> int:
        """Frame height after FFmpeg applies the display-matrix rotation."""
        return self.width if self.rotation % 180 == 90 else self.height
