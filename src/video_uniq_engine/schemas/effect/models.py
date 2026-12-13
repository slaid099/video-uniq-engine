"""Effect planning data models shared by the registry and render layer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect, Segment

__all__ = [
    "AssetInput",
    "DctPrepass",
    "EffectContext",
    "EffectDefinition",
    "EffectPlan",
    "EffectPlanner",
    "ProfilePlan",
]


@dataclass(frozen=True)
class AssetInput:
    """One additional FFmpeg input owned by a compositing plan.

    ``input_index`` is the plan-local FFmpeg input number starting at one.
    The composer rewrites it to the global input index of the render command.
    ``loop`` selects the FFmpeg input loop policy, while ``trim`` records the
    planned output trim in seconds; the graph itself performs that trim.
    """

    path: Path
    input_index: int
    loop: Literal["none", "stream"] = "none"
    trim: float | None = None

    def __post_init__(self) -> None:
        """Reject an input that cannot be addressed by an FFmpeg graph."""
        if self.input_index < 1:
            raise ValueError("asset input index must be positive")
        if self.trim is not None and self.trim <= 0:
            raise ValueError("asset trim must be positive")


@dataclass(frozen=True)
class DctPrepass:
    """Resolved streaming DCT pre-pass parameters for the render service.

    The pre-pass runs two FFmpeg processes around a bounded NumPy frame pipe.
    Every value is drawn during planning so the manifest and the rendered
    output describe the same decision.
    """

    block_size: int
    strength: float
    freq_threshold: float
    seed: int
    width: int
    height: int
    fps: float
    video_duration: float
    has_audio: bool
    input_matrix: str
    input_range: str


@dataclass(frozen=True)
class EffectContext:
    """Read-only facts an effect planner needs to build its plan.

    ``geometry`` is the actual frame size entering this stage. It is ``None``
    for the first stage, where the source frame is used, and carries the
    previous plan's output for every later stage. ``canonical`` is true once an
    earlier stage has already converted the frame to the engine color contract,
    so later pixel stages must not repeat that conversion.
    """

    source: MediaInfo
    input_duration: float
    seed: int
    strip_fps: bool
    has_audio: bool
    geometry: Geometry | None = None
    canonical: bool = False


@dataclass(frozen=True)
class EffectPlan:
    """One effect stage: optional timing map, graphs and QC expectations.

    ``prepass_filter_complex`` is a separate FFmpeg pass over the source file
    that runs before the composed ``filter_complex``. At most one effect per
    profile may declare it, and only as the first effect of the recipe.
    ``prepass_dct`` is the streaming NumPy variant of that pre-pass. It is
    mutually exclusive with ``prepass_filter_complex``.
    ``applied_effects`` carries per-effect manifest entries when one stage
    merges several registry effects, such as the color, texture and frequency
    waves. ``extra_inputs`` lists additional media files consumed by one
    compositing stage; they are addressed locally as ``[1:v]``, ``[2:v]`` and
    the stage must return ``[vout2]`` instead of ``[vout]``.
    """

    segments: tuple[Segment, ...] | None
    filter_complex: str | None
    expected_duration: float
    geometry: Geometry | None
    qc_profile: QcProfile
    prepass_filter_complex: str | None = None
    prepass_dct: DctPrepass | None = None
    applied_effects: tuple[AppliedEffect, ...] | None = None
    extra_inputs: tuple[AssetInput, ...] = ()


EffectPlanner = Callable[[EffectContext, Any], EffectPlan]


@dataclass(frozen=True)
class EffectDefinition:
    """Typed parameters, planner and frame contract of one registered effect."""

    params_model: type[BaseModel]
    planner: EffectPlanner
    normalizes_geometry: bool = False
    group: str | None = None


@dataclass(frozen=True)
class ProfilePlan:
    """All effects of one profile planned in order."""

    plans: tuple[EffectPlan, ...]
    segments: tuple[Segment, ...] | None
    expected_duration: float
    qc_profile: QcProfile
    effects: tuple[AppliedEffect, ...]
    prepass_filter_complex: str | None = None
    prepass_dct: DctPrepass | None = None
