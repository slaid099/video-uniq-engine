"""Effect planning protocol shared by every registered effect."""

from __future__ import annotations

from video_uniq_engine.schemas.effect.models import (
    EffectContext,
    EffectPlan,
    EffectPlanner,
)
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile
from video_uniq_engine.utils.geometry import even_size

__all__ = [
    "EffectContext",
    "EffectPlan",
    "EffectPlanner",
    "input_geometry",
    "normalize_video_graph",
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


def input_geometry(context: EffectContext) -> Geometry:
    """Return the actual, possibly odd, frame size of the current stage."""
    if context.geometry is not None:
        return context.geometry
    return Geometry(width=context.source.width, height=context.source.height)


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
