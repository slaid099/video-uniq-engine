"""Explicit effect registry and generic plan composition.

The registry is a plain dictionary populated by this module only. No dynamic
plugin import exists, and the render service never names a concrete effect.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ValidationError

from video_uniq_engine.effects.plan import EffectContext, EffectPlan, EffectPlanner
from video_uniq_engine.effects.segment_speed import plan_segment_speed
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.common.validation import format_validation_error
from video_uniq_engine.schemas.job.models import ProfileEffect, SegmentSpeedParams
from video_uniq_engine.schemas.qc.models import QcProfile

__all__ = [
    "EFFECT_REGISTRY",
    "EffectDefinition",
    "compose_filter",
    "merge_qc_profiles",
    "plan_effect",
]


@dataclass(frozen=True)
class EffectDefinition:
    """Typed parameters and planner of one registered effect."""

    params_model: type[BaseModel]
    planner: EffectPlanner


EFFECT_REGISTRY: dict[str, EffectDefinition] = {
    "segment_speed": EffectDefinition(
        params_model=SegmentSpeedParams,
        planner=plan_segment_speed,
    ),
}


def plan_effect(effect: ProfileEffect, context: EffectContext) -> EffectPlan:
    """Validate one effect's parameters and build its plan.

    Raises:
        EngineError: With ``unknown_effect`` for an unregistered name and with
            ``invalid_job`` for parameters outside the typed contract.
    """
    definition = EFFECT_REGISTRY.get(effect.name)
    if definition is None:
        raise EngineError("unknown_effect", f"unknown effect: {effect.name}")
    try:
        params = definition.params_model.model_validate(effect.params)
    except ValidationError as exc:
        raise EngineError(
            "invalid_job",
            f"effect {effect.name}: {format_validation_error(exc)}",
        ) from exc
    return definition.planner(context, params)


def compose_filter(plans: Sequence[EffectPlan], *, has_audio: bool) -> str:
    """Chain every non-empty effect graph into one ``filter_complex`` string."""
    parts: list[str] = []
    video_label = "[0:v:0]"
    audio_label = "[0:a:0]" if has_audio else None
    last_video: str | None = None
    last_audio: str | None = None
    for index, plan in enumerate(plans):
        if plan.filter_complex is None:
            continue
        graph, video_label, audio_label = _stage_graph(
            plan.filter_complex,
            index,
            video_label,
            audio_label,
        )
        parts.append(graph)
        last_video = f"[vstage{index}]"
        if f"[astage{index}]" in graph:
            last_audio = f"[astage{index}]"
    if not parts or last_video is None:
        return _passthrough_graph(has_audio)
    combined = ";".join(parts).replace(last_video, "[vout]")
    if last_audio is not None:
        combined = combined.replace(last_audio, "[aout]")
    elif has_audio:
        combined = f"{combined};[0:a:0]anull[aout]"
    return combined


def merge_qc_profiles(plans: Sequence[EffectPlan]) -> QcProfile:
    """Merge per-effect QC expectations, rejecting conflicting geometry."""
    geometries = [plan.geometry for plan in plans if plan.geometry is not None]
    if any(geometry != geometries[-1] for geometry in geometries):
        raise EngineError("invalid_job", "profile effects disagree on output geometry")
    temporal = "segment_map" if any(plan.segments is not None for plan in plans) else "identity"
    audio = "drop" if any(plan.qc_profile.audio == "drop" for plan in plans) else "preserve"
    return QcProfile(
        temporal_mapping=_temporal(temporal),
        expected_geometry=geometries[-1] if geometries else None,
        audio=_audio(audio),
    )


def _temporal(value: str) -> Literal["segment_map", "identity"]:
    """Narrow a computed temporal mapping to the closed schema vocabulary."""
    return "segment_map" if value == "segment_map" else "identity"


def _audio(value: str) -> Literal["preserve", "drop"]:
    """Narrow a computed audio expectation to the closed schema vocabulary."""
    return "drop" if value == "drop" else "preserve"


def _stage_graph(
    graph: str,
    index: int,
    video_label: str,
    audio_label: str | None,
) -> tuple[str, str, str | None]:
    """Rewrite one planner graph to consume and produce unique stage labels."""
    video_stage = f"[vstage{index}]"
    audio_stage = f"[astage{index}]"
    if "[vout]" not in graph:
        raise EngineError("invalid_effect", "effect graph has no video output")
    if "[ain]" in graph and "[aout]" not in graph:
        raise EngineError("invalid_effect", "effect consumes audio without an audio output")
    rendered = graph.replace("[vin]", video_label)
    if "[ain]" in rendered:
        if audio_label is None:
            raise EngineError("invalid_effect", "effect requires audio from a silent source")
        rendered = rendered.replace("[ain]", audio_label)
    rendered = rendered.replace("[vout]", video_stage)
    if "[aout]" in rendered:
        if audio_label is None:
            raise EngineError("invalid_effect", "effect produced audio from a silent source")
        rendered = rendered.replace("[aout]", audio_stage)
        return rendered, video_stage, audio_stage
    return rendered, video_stage, audio_label


def _passthrough_graph(has_audio: bool) -> str:
    """Build a minimal graph when no effect contributes a filter."""
    graph = "[0:v:0]null[vout]"
    if has_audio:
        graph = f"{graph};[0:a:0]anull[aout]"
    return graph
