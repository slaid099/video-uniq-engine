"""Explicit effect registry; no dynamic plugin imports."""

from __future__ import annotations

from collections.abc import Callable

from video_uniq_engine.effects.segment_speed import build_segments
from video_uniq_engine.schemas.job.models import SegmentSpeedParams
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["EFFECT_REGISTRY"]

EffectBuilder = Callable[[float, float, SegmentSpeedParams, int], list[Segment]]

EFFECT_REGISTRY: dict[str, EffectBuilder] = {
    "segment_speed": build_segments,
}
