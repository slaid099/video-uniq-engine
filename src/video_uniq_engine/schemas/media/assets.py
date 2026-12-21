"""Typed media assets selected for compositing and audio stages."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from video_uniq_engine.schemas.media.models import AudioInfo, MediaInfo

__all__ = [
    "AssetChoice",
    "AssetRecord",
    "AudioAssetChoice",
    "AudioAssetRecord",
    "OverlayAssetPool",
]


@dataclass(frozen=True)
class AssetRecord:
    """One readable external asset selected for a compositing stage."""

    path: Path
    asset_id: str
    sha256: str
    info: MediaInfo

    @property
    def duration(self) -> float:
        """Return the asset timeline duration in seconds."""
        return self.info.timeline_duration

    @property
    def pix_fmt(self) -> str | None:
        """Return the probed pixel format of the asset."""
        return self.info.pix_fmt


@dataclass(frozen=True)
class AssetChoice:
    """Outcome of deterministic selection: a record or a machine reason."""

    asset: AssetRecord | None
    reason: str | None


@dataclass(frozen=True)
class OverlayAssetPool:
    """Validated overlay manifest pool with its file digest."""

    manifest_sha256: str
    assets: tuple[AssetRecord, ...]


@dataclass(frozen=True)
class AudioAssetRecord:
    """One readable external audio asset selected for replacement."""

    path: Path
    asset_id: str
    sha256: str
    info: AudioInfo

    @property
    def duration(self) -> float:
        """Return the audio asset duration in seconds."""
        return self.info.duration

    @property
    def sample_rate(self) -> int | None:
        """Return the probed sample rate of the asset."""
        return self.info.sample_rate

    @property
    def channels(self) -> int | None:
        """Return the probed channel count of the asset."""
        return self.info.channels

    @property
    def channel_layout(self) -> str | None:
        """Return the probed channel layout of the asset."""
        return self.info.channel_layout


@dataclass(frozen=True)
class AudioAssetChoice:
    """Outcome of deterministic audio selection: a record or a machine reason."""

    asset: AudioAssetRecord | None
    reason: str | None
