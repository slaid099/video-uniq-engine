"""Explicit effect registry and generic plan composition.

The registry is a plain dictionary populated by this module only. No dynamic
plugin import exists, and the render service never names a concrete effect.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ValidationError

from video_uniq_engine.effects.camera import (
    plan_camera_jitter,
    plan_rotation_wobble,
    plan_zoom_breathing,
)
from video_uniq_engine.effects.color import COLOR_EFFECT_DEFINITIONS, plan_color_group
from video_uniq_engine.effects.composition import plan_crop_zoom, plan_vignette
from video_uniq_engine.effects.geometry import (
    plan_aspect_ratio_fill,
    plan_crop,
    plan_pad,
    plan_rotate,
)
from video_uniq_engine.effects.humanize import (
    plan_brightness_flicker,
    plan_gate_weave,
    plan_random_zoom_jumps,
)
from video_uniq_engine.effects.micro_cuts import plan_micro_cuts
from video_uniq_engine.effects.segment_speed import plan_segment_speed
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.common.validation import format_validation_error
from video_uniq_engine.schemas.effect.models import (
    EffectContext,
    EffectDefinition,
    EffectPlan,
)
from video_uniq_engine.schemas.effect.params import (
    AspectRatioFillParams,
    BrightnessFlickerParams,
    CameraJitterParams,
    CropParams,
    CropZoomParams,
    GateWeaveParams,
    MicroCutsParams,
    PadParams,
    RandomZoomJumpsParams,
    RotateParams,
    RotationWobbleParams,
    VignetteParams,
    ZoomBreathingParams,
)
from video_uniq_engine.schemas.job.models import ProfileEffect, SegmentSpeedParams
from video_uniq_engine.schemas.qc.models import QcProfile

__all__ = [
    "EFFECT_REGISTRY",
    "EffectDefinition",
    "compose_filter",
    "merge_qc_profiles",
    "plan_effect",
    "plan_effect_group",
]


EFFECT_REGISTRY: dict[str, EffectDefinition] = {
    "segment_speed": EffectDefinition(
        params_model=SegmentSpeedParams,
        planner=plan_segment_speed,
    ),
    **COLOR_EFFECT_DEFINITIONS,
    "rotate": EffectDefinition(RotateParams, plan_rotate, normalizes_geometry=True),
    "crop": EffectDefinition(CropParams, plan_crop, normalizes_geometry=True),
    "pad": EffectDefinition(PadParams, plan_pad, normalizes_geometry=True),
    "aspect_ratio_fill": EffectDefinition(
        AspectRatioFillParams,
        plan_aspect_ratio_fill,
        normalizes_geometry=True,
    ),
    "crop_zoom": EffectDefinition(CropZoomParams, plan_crop_zoom, normalizes_geometry=True),
    "vignette": EffectDefinition(VignetteParams, plan_vignette, normalizes_geometry=True),
    "zoom_breathing": EffectDefinition(
        ZoomBreathingParams,
        plan_zoom_breathing,
        normalizes_geometry=True,
    ),
    "camera_jitter": EffectDefinition(
        CameraJitterParams,
        plan_camera_jitter,
        normalizes_geometry=True,
    ),
    "rotation_wobble": EffectDefinition(
        RotationWobbleParams,
        plan_rotation_wobble,
        normalizes_geometry=True,
    ),
    "random_zoom_jumps": EffectDefinition(
        RandomZoomJumpsParams,
        plan_random_zoom_jumps,
        normalizes_geometry=True,
    ),
    "gate_weave": EffectDefinition(GateWeaveParams, plan_gate_weave, normalizes_geometry=True),
    "brightness_flicker": EffectDefinition(
        BrightnessFlickerParams,
        plan_brightness_flicker,
        normalizes_geometry=True,
    ),
    "micro_cuts": EffectDefinition(
        MicroCutsParams,
        plan_micro_cuts,
        normalizes_geometry=True,
    ),
}


def plan_effect(effect: ProfileEffect, context: EffectContext) -> EffectPlan:
    """Validate one effect's parameters and build its plan.

    Raises:
        EngineError: With ``unknown_effect`` for an unregistered name and with
            ``invalid_job`` for parameters outside the typed contract.
    """
    return plan_effect_group((effect,), context)


def plan_effect_group(
    effects: Sequence[ProfileEffect],
    context: EffectContext,
) -> EffectPlan:
    """Plan one stage that may merge several color effects.

    Only color-wave effects share a stage, because their donor RNG order is one
    stream and their five eq-compatible parameters must become one filter. Any
    other multi-effect group is a permanent recipe error; the planner places
    the merged color stage at the first color entry of the profile.
    """
    if not effects:
        raise EngineError("invalid_job", "effect group must not be empty")
    definitions = [_definition(effect.name) for effect in effects]
    if len(effects) == 1:
        return definitions[0].planner(context, _validated_params(effects[0], definitions[0]))
    if not all(definition.group == "color" for definition in definitions):
        raise EngineError("invalid_job", "only color effects may share one stage")
    entries = tuple(
        (effect.name, _validated_params(effect, definition))
        for effect, definition in zip(effects, definitions, strict=True)
    )
    return plan_color_group(context, entries)


def _definition(name: str) -> EffectDefinition:
    """Return one registered effect definition or raise ``unknown_effect``."""
    definition = EFFECT_REGISTRY.get(name)
    if definition is None:
        raise EngineError("unknown_effect", f"unknown effect: {name}")
    return definition


def _validated_params(effect: ProfileEffect, definition: EffectDefinition) -> BaseModel:
    """Validate one profile entry against its typed parameter model."""
    try:
        return definition.params_model.model_validate(effect.params)
    except ValidationError as exc:
        raise EngineError(
            "invalid_job",
            f"effect {effect.name}: {format_validation_error(exc)}",
        ) from exc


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
    """Merge per-effect QC expectations along the planned stage chain.

    Every plan declares the geometry it produces, so a later stage may change
    the frame size of an earlier one. The merged contract expects the final
    stage geometry, which must still be even.
    """
    geometries = [plan.geometry for plan in plans if plan.geometry is not None]
    final_geometry = geometries[-1] if geometries else None
    if final_geometry is not None and (
        final_geometry.width % 2 != 0 or final_geometry.height % 2 != 0
    ):
        raise EngineError("invalid_job", "profile output geometry must be even")
    temporal = "segment_map" if any(plan.segments is not None for plan in plans) else "identity"
    audio = "drop" if any(plan.qc_profile.audio == "drop" for plan in plans) else "preserve"
    windows = tuple(
        window for plan in plans for window in plan.qc_profile.intentional_solid_windows
    )
    output_color = next(
        (
            plan.qc_profile.output_color
            for plan in reversed(plans)
            if plan.qc_profile.output_color is not None
        ),
        None,
    )
    return QcProfile(
        temporal_mapping=_temporal(temporal),
        expected_geometry=final_geometry,
        audio=_audio(audio),
        intentional_solid_windows=windows,
        output_color=output_color,
        color_adjusted=any(plan.qc_profile.color_adjusted for plan in plans),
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
