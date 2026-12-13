"""Shared filter-graph fragments and the pixel-stage plan contract.

Texture, frequency and particle stages all follow the same contract: a source
that has not reached the engine color space gets one canonical scale prefix,
the stage never changes geometry or duration, and it always ends in the
canonical pixel format. Keeping the prefix in one helper prevents a later stage
from converting an already-canonical frame a second time.
"""

from __future__ import annotations

from collections.abc import Sequence

from video_uniq_engine.effects.lut3d import canonical_scale_filter
from video_uniq_engine.effects.plan import input_geometry
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.qc.models import OutputColor, QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect
from video_uniq_engine.utils.ffmpeg import CANONICAL_PIX_FMT

__all__ = [
    "compose_pixel_graph",
    "format_float",
    "pixel_plan",
    "pixel_prefix",
    "quote_value",
]


def pixel_prefix(context: EffectContext) -> str | None:
    """Return the one-time canonical scale prefix for a pixel stage."""
    if context.canonical:
        return None
    return canonical_scale_filter(context.source)


def compose_pixel_graph(prefix: str | None, filters: Sequence[str]) -> str | None:
    """Join a canonical prefix and filter chain into one ``[vin]...[vout]``."""
    parts = [part for part in (prefix, *filters) if part]
    if not parts:
        return None
    body = ",".join(parts)
    if not (body == f"format={CANONICAL_PIX_FMT}" or body.endswith(f",format={CANONICAL_PIX_FMT}")):
        body = f"{body},format={CANONICAL_PIX_FMT}"
    return f"[vin]{body}[vout]"


def pixel_plan(
    context: EffectContext,
    graph: str | None,
    applied: tuple[AppliedEffect, ...],
) -> EffectPlan:
    """Wrap a geometry-preserving pixel graph in the shared output contract."""
    geometry = input_geometry(context)
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=context.input_duration,
        geometry=geometry,
        qc_profile=QcProfile(expected_geometry=geometry, output_color=OutputColor()),
        applied_effects=applied,
    )


def quote_value(value: str) -> str:
    """Quote one FFmpeg filter value, protecting commas and embedded quotes."""
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def format_float(value: float) -> str:
    """Format a graph parameter with a stable six-decimal precision."""
    return f"{value:.6f}"
