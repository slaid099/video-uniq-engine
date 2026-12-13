"""Composition effects: crop zoom and vignette."""

from __future__ import annotations

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    input_geometry,
    skip_plan,
    source_geometry,
    video_plan,
)
from video_uniq_engine.schemas.effect.params import CropZoomParams, VignetteParams
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.utils.geometry import MIN_CROP_DIM, clamp_crop_expr, even_size

__all__ = [
    "SEED_CROP_ZOOM",
    "SEED_VIGNETTE",
    "plan_crop_zoom",
    "plan_vignette",
]

SEED_CROP_ZOOM = 850
SEED_VIGNETTE = 870


def plan_crop_zoom(context: EffectContext, params: CropZoomParams) -> EffectPlan:
    """Plan a donor crop percentage followed by a scale back to source size."""
    current = input_geometry(context)
    rng = effect_rng(context.seed, "crop_zoom")
    percent = rng.uniform(params.crop_zoom_min, params.crop_zoom_max)
    fraction = percent / 100.0
    width, height = even_size(current.width, current.height)
    crop_width, crop_height = even_size(
        max(MIN_CROP_DIM, int(current.width * (1.0 - fraction))),
        max(MIN_CROP_DIM, int(current.height * (1.0 - fraction))),
    )
    graph = (
        f"[vin]crop='{clamp_crop_expr(crop_width)}':"
        f"'{clamp_crop_expr(crop_height, axis='h')}'"
        f":(iw-ow)/2:(ih-oh)/2,scale={width}:{height}[vout]"
    )
    return video_plan(context, graph, Geometry(width=width, height=height))


def plan_vignette(context: EffectContext, params: VignetteParams) -> EffectPlan:
    """Plan the donor probability gate and strength-derived vignette angle."""
    geometry = source_geometry(context)
    rng = effect_rng(context.seed, "vignette")
    probability = rng.uniform(params.vignette_probability_min, params.vignette_probability_max)
    if rng.random() > probability:
        return skip_plan(context, geometry)
    strength = rng.uniform(params.vignette_strength_min, params.vignette_strength_max)
    angle = f"PI/{max(1, int(10 - strength * 7))}"
    graph = f"[vin]vignette=mode=forward:angle={angle}"
    current = input_geometry(context)
    if (geometry.width, geometry.height) != (current.width, current.height):
        graph = f"{graph},crop={geometry.width}:{geometry.height}"
    graph = f"{graph}[vout]"
    return video_plan(context, graph, geometry)
