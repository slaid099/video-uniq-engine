"""Geometry effects: rotate, crop, pad and aspect-ratio fill."""

from __future__ import annotations

import math

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    input_geometry,
    normalize_video_graph,
    skip_plan,
    source_geometry,
    video_plan,
)
from video_uniq_engine.schemas.effect.params import (
    AspectRatioFillParams,
    CropParams,
    PadParams,
    RotateParams,
)
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.utils.geometry import (
    MIN_CROP_DIM,
    ceil_even,
    clamp_blur_radius,
    clamp_crop_expr,
    even_size,
    rotation_cover_scale,
)

__all__ = [
    "SEED_ASPECT_RATIO_FILL",
    "SEED_GEOMETRY",
    "aspect_ratio_fill_filter",
    "plan_aspect_ratio_fill",
    "plan_crop",
    "plan_pad",
    "plan_rotate",
    "rotate_filter",
]

SEED_GEOMETRY = 100
SEED_ASPECT_RATIO_FILL = 100


def plan_rotate(context: EffectContext, params: RotateParams) -> EffectPlan:
    """Plan a rotation that scales enough to keep every corner filled."""
    geometry = source_geometry(context)
    current = input_geometry(context)
    angle = effect_rng(context.seed, "rotate").uniform(params.rotate_min, params.rotate_max)
    graph = rotate_filter(current.width, current.height, angle)
    return video_plan(context, graph, geometry)


def rotate_filter(width: int, height: int, angle_degrees: float) -> str | None:
    """Build a rotate graph with minimal corner coverage and an even crop."""
    even_width, even_height = even_size(width, height)
    if angle_degrees == 0.0:
        return normalize_video_graph(width, height)
    cover = rotation_cover_scale(width, height, angle_degrees)
    scaled_width = ceil_even(math.ceil(width * cover) + 2)
    scaled_height = ceil_even(math.ceil(height * cover) + 2)
    radians = math.radians(angle_degrees)
    return (
        f"[vin]scale={scaled_width}:{scaled_height},"
        f"rotate={radians:.9f}:fillcolor=black@0,"
        f"crop={even_width}:{even_height}:(iw-{even_width})/2:(ih-{even_height})/2[vout]"
    )


def plan_crop(context: EffectContext, params: CropParams) -> EffectPlan:
    """Plan a donor-style edge crop with runtime-clamped bounds."""
    current = input_geometry(context)
    rng = effect_rng(context.seed, "crop")
    crop_width = rng.randint(params.crop_min, params.crop_max)
    crop_height = rng.randint(params.crop_min, params.crop_max)
    out_width, out_height = even_size(
        max(MIN_CROP_DIM, current.width - crop_width),
        max(MIN_CROP_DIM, current.height - crop_height),
    )
    start_x = min(rng.randint(0, crop_width), max(0, current.width - out_width))
    start_y = min(rng.randint(0, crop_height), max(0, current.height - out_height))
    x_expr = f"min({start_x},max(0,iw-{out_width}))"
    y_expr = f"min({start_y},max(0,ih-{out_height}))"
    graph = (
        f"[vin]crop='{clamp_crop_expr(out_width)}':"
        f"'{clamp_crop_expr(out_height, axis='h')}'"
        f":'{x_expr}':'{y_expr}'[vout]"
    )
    return video_plan(context, graph, Geometry(width=out_width, height=out_height))


def plan_pad(context: EffectContext, params: PadParams) -> EffectPlan:
    """Plan a black border with an even output size and random offset."""
    current = input_geometry(context)
    rng = effect_rng(context.seed, "pad")
    pad_width = rng.randint(params.pad_min, params.pad_max)
    pad_height = rng.randint(params.pad_min, params.pad_max)
    out_width = ceil_even(current.width + pad_width)
    out_height = ceil_even(current.height + pad_height)
    offset_x = min(rng.randint(0, pad_width), out_width - current.width)
    offset_y = min(rng.randint(0, pad_height), out_height - current.height)
    graph = f"[vin]pad={out_width}:{out_height}:{offset_x}:{offset_y}:black[vout]"
    return video_plan(context, graph, Geometry(width=out_width, height=out_height))


def plan_aspect_ratio_fill(
    context: EffectContext,
    params: AspectRatioFillParams,
) -> EffectPlan:
    """Plan a target resize with a blurred cover background and full foreground."""
    if params.target_width == 0 and params.target_height == 0:
        return skip_plan(context)
    width, height = even_size(params.target_width, params.target_height)
    rng = effect_rng(context.seed, "aspect_ratio_fill")
    blur_sigma = int(
        rng.uniform(params.background_blur_sigma_min, params.background_blur_sigma_max)
    )
    scale_factor = rng.uniform(
        params.background_scale_factor_min,
        params.background_scale_factor_max,
    )
    geometry = Geometry(width=width, height=height)
    graph = aspect_ratio_fill_filter(
        width,
        height,
        blur_sigma=int(clamp_blur_radius(width, height, blur_sigma)),
        scale_factor=scale_factor,
    )
    return video_plan(context, graph, geometry)


def aspect_ratio_fill_filter(
    width: int,
    height: int,
    *,
    blur_sigma: int,
    scale_factor: float,
) -> str:
    """Build split-cover-background and contain-foreground chains."""
    background = (
        f"[bgsrc]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    )
    if scale_factor > 1.0:
        scaled_width = ceil_even(math.ceil(width * scale_factor))
        scaled_height = ceil_even(math.ceil(height * scale_factor))
        background = f"{background},scale={scaled_width}:{scaled_height},crop={width}:{height}"
    if blur_sigma > 0:
        background = (
            f"{background},boxblur=luma_radius={blur_sigma}:luma_power=1:"
            "chroma_radius=0:chroma_power=1"
        )
    foreground = (
        f"[fgsrc]scale={width}:{height}:force_original_aspect_ratio=decrease,"
        "scale=trunc(iw/2)*2:trunc(ih/2)*2[fg]"
    )
    return (
        f"[vin]split=2[bgsrc][fgsrc];{background}[bg];{foreground};"
        f"[bg][fg]overlay=(main_w-overlay_w)/2:(main_h-overlay_h)/2,"
        f"format=yuv420p[vout]"
    )
