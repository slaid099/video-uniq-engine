"""Effect planning protocol shared by every registered effect."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["EffectContext", "EffectPlan", "EffectPlanner"]


@dataclass(frozen=True)
class EffectContext:
    """Read-only facts an effect planner needs to build its plan."""

    source: MediaInfo
    input_duration: float
    seed: int
    strip_fps: bool
    has_audio: bool


@dataclass(frozen=True)
class EffectPlan:
    """One effect stage: optional timing map, filter graph and QC expectations."""

    segments: tuple[Segment, ...] | None
    filter_complex: str | None
    expected_duration: float
    geometry: Geometry | None
    qc_profile: QcProfile


EffectPlanner = Callable[[EffectContext, Any], EffectPlan]
