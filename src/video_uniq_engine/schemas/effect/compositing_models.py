"""Resolved overlay values shared by the planner and its graph builders."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from video_uniq_engine.schemas.effect.compositing_params import BlendMode

__all__ = ["OverlayDraw", "OverlayLoop"]


@dataclass(frozen=True)
class OverlayDraw:
    """One resolved draw from the overlay ``seed + 500`` stream."""

    blend: BlendMode
    probability: float
    roll: float
    rotation: int
    hflip: bool
    vflip: bool
    hue: float | None
    scale: float
    opacity: float
    speed: float
    reverse: bool
    offset_x: float = 0.0
    offset_y: float = 0.0


@dataclass(frozen=True)
class OverlayLoop:
    """Resolved loop policy of one overlay asset."""

    mode: Literal["none", "stream", "ping_pong"]
    segments: int = 0
    reverse: bool = False
    trim: float | None = None
    reverse_skipped: Literal["reverse_memory_budget", "stream_loop"] | None = None
