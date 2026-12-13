"""Typed media assets selected for compositing stages."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from video_uniq_engine.schemas.media.models import MediaInfo

__all__ = ["AssetChoice", "AssetRecord"]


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
