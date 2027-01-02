"""Effect planning protocol shared by every registered effect."""

from __future__ import annotations

from pydantic import BaseModel

from video_uniq_engine.effects.lut3d import canonical_scale_filter
from video_uniq_engine.schemas.effect.models import (
    AssetInput,
    EffectContext,
    EffectPlan,
    EffectPlanner,
)
from video_uniq_engine.schemas.qc.models import Geometry, OutputColor, QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect
from video_uniq_engine.utils.geometry import even_size

__all__ = [
    "EffectContext",
    "EffectPlan",
    "EffectPlanner",
    "composite_plan",
    "input_geometry",
    "normalize_video_graph",
    "resolution_cover_crop_graph",
    "skipped_effect_plan",
    "skip_plan",
    "source_geometry",
    "video_plan",
]


def normalize_video_graph(width: int, height: int) -> str | None:
    """Return an even-size crop graph, or ``None`` when the frame is even."""
    even_width, even_height = even_size(width, height)
    if (even_width, even_height) == (width, height):
        return None
    return f"[vin]crop={even_width}:{even_height}[vout]"


def resolution_cover_crop_graph(width: int, height: int) -> str:
    """Return the scale-to-cover and centered-crop graph of one class frame.

    The scale preserves the source aspect ratio until both target dimensions
    are covered, then the crop removes only the excess. There is no pad,
    letterbox or stretch, so the output frame is exactly ``width`` x
    ``height`` for any source size and display orientation.
    """
    return (
        f"[vin]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1[vout]"
    )


def input_geometry(context: EffectContext) -> Geometry:
    """Return the actual, possibly odd, frame size of the current stage."""
    if context.geometry is not None:
        return context.geometry
    return Geometry(width=context.source.display_width, height=context.source.display_height)


def source_geometry(context: EffectContext) -> Geometry:
    """Return the even output geometry matching the current stage input."""
    geometry = input_geometry(context)
    width, height = even_size(geometry.width, geometry.height)
    return Geometry(width=width, height=height)


def skip_plan(context: EffectContext, geometry: Geometry | None = None) -> EffectPlan:
    """Build a duration-preserving plan that only normalizes odd dimensions."""
    target = source_geometry(context) if geometry is None else geometry
    current = input_geometry(context)
    graph = normalize_video_graph(current.width, current.height)
    return video_plan(context, graph, target)


def video_plan(
    context: EffectContext,
    graph: str | None,
    geometry: Geometry,
    *,
    expected_duration: float | None = None,
) -> EffectPlan:
    """Build a duration-preserving video plan with shared QC expectations."""
    duration = context.input_duration if expected_duration is None else expected_duration
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=duration,
        geometry=geometry,
        qc_profile=QcProfile(expected_geometry=geometry),
    )


def composite_plan(
    context: EffectContext,
    graph: str | None,
    geometry: Geometry,
    applied: tuple[AppliedEffect, ...],
    *,
    extra_inputs: tuple[AssetInput, ...] = (),
) -> EffectPlan:
    """Build a compositing stage with an explicit identity QC time map.

    The stage keeps the main video duration and audio stream; only the picture
    changes. ``extra_inputs`` are addressed plan-locally as ``[1:v]`` and the
    graph must return ``[vout2]`` when any external input is present. A source
    outside the canonical color space is converted once before the composite
    math, so the stage may safely claim the canonical output contract.
    """
    graph = _canonical_graph(context, graph)
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=context.input_duration,
        geometry=geometry,
        qc_profile=QcProfile(
            temporal_mapping="identity",
            expected_geometry=geometry,
            audio="preserve",
            output_color=OutputColor(),
        ),
        applied_effects=applied,
        extra_inputs=extra_inputs,
    )


def _canonical_graph(context: EffectContext, graph: str | None) -> str | None:
    """Insert the one-time canonical color prefix before the main input.

    A compositing graph changes pixels but does not otherwise convert range or
    matrix. Claiming the output color contract without this prefix would let a
    later color stage skip the conversion on a full-range source. A skipped
    stage with no graph still gets the prefix alone, so it is never a passthrough
    that leaves non-canonical samples behind.
    """
    if context.canonical:
        return graph
    prefix = canonical_scale_filter(context.source)
    if prefix is None:
        return graph
    if graph is None:
        return f"[vin]{prefix}[vout2]"
    return f"[vin]{prefix}[cmain];{graph.replace('[vin]', '[cmain]')}"


def skipped_effect_plan(
    context: EffectContext,
    name: str,
    params: BaseModel,
    reason: str,
    **extra: object,
) -> EffectPlan:
    """Build an explicit skip plan that never claims the effect was applied.

    The graph still normalizes an odd frame to the even output geometry, so the
    stage composes with the rest of the profile without changing the picture.
    ``extra`` records the resolved draw or the failed selection in the manifest.
    """
    geometry = source_geometry(context)
    current = input_geometry(context)
    graph = normalize_video_graph(current.width, current.height)
    payload = {**params.model_dump(mode="json"), **extra}
    entry = AppliedEffect(name=name, params=payload, applied=False, reason=reason)
    return composite_plan(context, graph, geometry, (entry,))
