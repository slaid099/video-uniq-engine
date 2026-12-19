"""Merge per-effect technical QC allowances along a planned stage chain."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from video_uniq_engine.schemas.qc.models import QcExpectations

__all__ = ["merge_expectations"]


def merge_expectations(
    expectations: Sequence[QcExpectations | None],
) -> QcExpectations | None:
    """Merge technical expectations; a declared allowance is never dropped."""
    present = [item for item in expectations if item is not None]
    if not present:
        return None
    return QcExpectations(
        size=next(
            (item.size for item in reversed(present) if item.size is not None),
            None,
        ),
        duration=next(
            (item.duration for item in reversed(present) if item.duration is not None),
            None,
        ),
        bars=_merge_bars(present),
        static=any(item.static for item in present),
        no_audio=any(item.no_audio for item in present),
        dark_corners=any(item.dark_corners for item in present),
        flicker=any(item.flicker for item in present),
        black_frames=any(item.black_frames for item in present),
        audio_silence=any(item.audio_silence for item in present),
        audio_clipping=any(item.audio_clipping for item in present),
    )


def _merge_bars(
    expectations: Sequence[QcExpectations],
) -> Literal["none", "letterbox", "pillarbox", "both"]:
    """Union the declared bar allowances of every stage."""
    letterbox = any(item.bars in {"letterbox", "both"} for item in expectations)
    pillarbox = any(item.bars in {"pillarbox", "both"} for item in expectations)
    if letterbox and pillarbox:
        return "both"
    if letterbox:
        return "letterbox"
    if pillarbox:
        return "pillarbox"
    return "none"
