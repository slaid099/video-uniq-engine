"""Generic effect plan composition over the explicit registry.

Every registered effect is looked up by name; the render service never names a
concrete effect. Effects registered with the same ``group`` are merged into one
stage in donor draw order, so a shared random stream is replayed exactly once.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from pydantic import BaseModel, ValidationError

from video_uniq_engine.effects.audio import plan_audio_group
from video_uniq_engine.effects.color import plan_color_group
from video_uniq_engine.effects.frequency import plan_frequency_group
from video_uniq_engine.effects.qc_merge import merge_expectations, merge_qc_profiles
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.effects.temporal import plan_timeline_group
from video_uniq_engine.effects.texture import plan_texture_group
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.common.validation import format_validation_error
from video_uniq_engine.schemas.effect.models import (
    AssetInput,
    EffectContext,
    EffectDefinition,
    EffectPlan,
)
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.qc.models import QcProfile

__all__ = [
    "EFFECT_REGISTRY",
    "EffectDefinition",
    "compose_filter",
    "merge_qc_profiles",
    "plan_effect",
    "plan_effect_group",
]

_GROUP_PLANNERS = {
    "color": plan_color_group,
    "texture": plan_texture_group,
    "frequency": plan_frequency_group,
    "timeline": plan_timeline_group,
    "audio": plan_audio_group,
}
_ASSET_LABEL = re.compile(r"\[(\d+):v\]")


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
    """Plan one stage that may merge effects from one shared donor stream.

    Only effects registered with the same ``group`` share a stage, because
    their donor RNG order is one stream. Any other multi-effect group is a
    permanent recipe error; the planner places the merged stage at the first
    entry of that group in the profile.
    """
    if not effects:
        raise EngineError("invalid_job", "effect group must not be empty")
    definitions = [_definition(effect.name) for effect in effects]
    if len(effects) == 1:
        plan = definitions[0].planner(context, _validated_params(effects[0], definitions[0]))
        return _with_expectations(plan, definitions)
    group = definitions[0].group
    if group is None or any(definition.group != group for definition in definitions):
        raise EngineError("invalid_job", "only effects of one shared stage may be grouped")
    planner = _GROUP_PLANNERS.get(group)
    if planner is None:
        raise EngineError("invalid_job", f"effect group cannot be merged: {group}")
    entries = tuple(
        (effect.name, _validated_params(effect, definition))
        for effect, definition in zip(effects, definitions, strict=True)
    )
    return _with_expectations(planner(context, entries), definitions)


def _with_expectations(
    plan: EffectPlan,
    definitions: Sequence[EffectDefinition],
) -> EffectPlan:
    """Attach merged expectations declared by the effect definitions."""
    expect = merge_expectations(
        [plan.qc_profile.expect, *(definition.qc_expectations for definition in definitions)]
    )
    if expect is None:
        return plan
    profile = plan.qc_profile.model_copy(update={"expect": expect})
    validated = QcProfile.model_validate(profile.model_dump())
    validated.__pydantic_fields_set__ = plan.qc_profile.model_fields_set | {"expect"}
    return replace(plan, qc_profile=validated)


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
    """Chain every non-empty effect graph into one ``filter_complex`` string.

    A compositing plan may consume additional file inputs. Its graph addresses
    them plan-locally as ``[1:v]``, ``[2:v]`` and so on, while the render
    command appends every plan's assets after the main input. This function
    rewrites those local labels to the global FFmpeg input numbers and turns
    the compositing output ``[vout2]`` into the usual stage label.
    """
    parts: list[str] = []
    video_label = "[0:v:0]"
    audio_label = "[0:a:0]" if has_audio else None
    last_video: str | None = None
    last_audio: str | None = None
    input_cursor = 1
    for index, plan in enumerate(plans):
        if plan.filter_complex is None:
            if plan.extra_inputs:
                raise EngineError("invalid_effect", "asset inputs require a filter graph")
            continue
        graph = plan.filter_complex
        if plan.extra_inputs:
            graph = _rewrite_asset_inputs(graph, plan.extra_inputs, input_cursor)
            input_cursor += len(plan.extra_inputs)
        graph = graph.replace("[vout2]", "[vout]")
        graph, video_label, audio_label = _stage_graph(
            graph,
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


def _rewrite_asset_inputs(
    graph: str,
    inputs: Sequence[AssetInput],
    base: int,
) -> str:
    """Rewrite plan-local asset input labels to global FFmpeg input numbers."""
    indices = sorted(asset.input_index for asset in inputs)
    if indices != list(range(1, len(inputs) + 1)):
        raise EngineError(
            "invalid_effect",
            "asset input indices must be unique and contiguous from one",
        )
    mapping = {asset.input_index: base + asset.input_index - 1 for asset in inputs}
    return _ASSET_LABEL.sub(
        lambda match: f"[{mapping.get(int(match.group(1)), int(match.group(1)))}:v]",
        graph,
    )


def _split_reused_input(graph: str, token: str, label: str, index: int) -> str:
    """Fan out one stage output that the graph consumes more than once.

    A source stream specifier may be referenced many times, but a filter output
    label may be consumed only once. Segment speed, for example, trims the same
    input per segment, so a class prefix makes an explicit split necessary.
    """
    count = graph.count(token)
    if count < 2 or not label.startswith(("[vstage", "[astage")):
        return graph
    audio = token == "[ain]"
    filter_name = "asplit" if audio else "split"
    stem = "as" if audio else "vs"
    outputs = [f"[{stem}{index}_{position}]" for position in range(count)]
    split = f"{label}{filter_name}={count}{''.join(outputs)};"
    for output in outputs:
        graph = graph.replace(token, output, 1)
    return split + graph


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
    rendered = _split_reused_input(graph, "[vin]", video_label, index)
    rendered = rendered.replace("[vin]", video_label)
    if "[ain]" in rendered:
        if audio_label is None:
            raise EngineError("invalid_effect", "effect requires audio from a silent source")
        rendered = _split_reused_input(rendered, "[ain]", audio_label, index)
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
