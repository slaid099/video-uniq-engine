"""Picture-in-picture and split-screen composition over an external video.

The main video stays the audio owner and the duration owner. A background
video from a root-bounded pool is looped by the render command and scaled to
the main geometry; the main video becomes either a smaller inset or one half
of a split screen. Every graph ends with an explicit trim to the main duration
and a PTS reset, so no implicit ``-shortest`` is needed.

The module also renders the source-derived ``self_blur`` mode: the same clip is
split into a zoomed and heavily blurred cover background and a scaled sharp
foreground, so no external asset or asset manifest is required.
"""

from __future__ import annotations

from collections.abc import Mapping
from random import Random
from typing import Any

from video_uniq_engine.effects.config import AssetRecord, background_choice
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    composite_plan,
    skipped_effect_plan,
    source_geometry,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.compositing_params import (
    PipCompositeParams,
    PipMode,
    PipPosition,
    SplitOrientation,
)
from video_uniq_engine.schemas.effect.models import AssetInput
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.schemas.result.models import AppliedEffect
from video_uniq_engine.utils.geometry import (
    ceil_even,
    clamp_blur_radius,
    even_dimension,
    even_size,
)

__all__ = ["PIP_POSITIONS", "SEED_PIP_COMPOSITE", "plan_pip_composite"]

SEED_PIP_COMPOSITE = 1200
PIP_POSITIONS: tuple[PipPosition, ...] = (
    "center",
    "top_left",
    "top_right",
    "bottom_left",
    "bottom_right",
)


def plan_pip_composite(
    context: EffectContext,
    params: PipCompositeParams,
) -> EffectPlan:
    """Plan one background composition with a deterministic mode and asset."""
    rng = effect_rng(context.seed, "pip_composite")
    mode, position, orientation = _resolve_mode(params, rng)
    if mode == "self_blur":
        return _self_blur_plan(context, params, rng)
    skip_probability = rng.uniform(params.pip_skip_min, params.pip_skip_max)
    roll = rng.random()
    skip_manifest = {
        "mode": mode,
        "position": position,
        "orientation": orientation,
        "skip_probability": round(skip_probability, 6),
        "roll": round(roll, 6),
        "asset_id": None,
        "asset_sha256": None,
    }
    if roll < skip_probability:
        return _skipped(context, params, "probability_skip", skip_manifest)
    scale = rng.uniform(params.pip_scale_min, params.pip_scale_max)
    choice = background_choice(rng, params.pip_dir)
    if choice.asset is None:
        reason = choice.reason or "asset_missing"
        if params.pip_require_asset:
            raise EngineError("asset_required", f"pip background is required: {reason}")
        return _skipped(context, params, reason, skip_manifest)
    return _applied_plan(
        context,
        params,
        mode,
        position,
        orientation,
        skip_probability,
        roll,
        scale,
        choice.asset,
    )


def _resolve_mode(
    params: PipCompositeParams,
    rng: Random,
) -> tuple[PipMode, PipPosition | None, SplitOrientation | None]:
    """Draw the mode and the one shape parameter it consumes."""
    mode: PipMode
    if params.pip_composite_mode is None:
        mode = rng.choice(params.pip_mode_pool)
    else:
        mode = params.pip_composite_mode
    position: PipPosition | None = None
    orientation: SplitOrientation | None = None
    if mode == "self_blur":
        return mode, position, orientation
    if mode == "pip":
        if params.pip_composite_position is None:
            position = rng.choice(params.pip_position_pool)
        else:
            position = params.pip_composite_position
    elif params.pip_composite_split_orientation is None:
        orientation = rng.choice(params.pip_split_orientation_pool)
    else:
        orientation = params.pip_composite_split_orientation
    return mode, position, orientation


def _applied_plan(
    context: EffectContext,
    params: PipCompositeParams,
    mode: PipMode,
    position: PipPosition | None,
    orientation: SplitOrientation | None,
    skip_probability: float,
    roll: float,
    scale: float,
    asset: AssetRecord,
) -> EffectPlan:
    """Build one applied pip or split-screen plan for the selected asset."""
    geometry = source_geometry(context)
    graph = _graph(context, mode, position, orientation, scale, geometry)
    entry = AppliedEffect(
        name="pip_composite",
        params={
            **params.model_dump(mode="json"),
            "mode": mode,
            "position": position,
            "orientation": orientation,
            "skip_probability": round(skip_probability, 6),
            "roll": round(roll, 6),
            "scale": round(scale, 6),
            "asset_id": asset.asset_id,
            "asset_sha256": asset.sha256,
            "asset": _asset_manifest(asset),
            "geometry": [geometry.width, geometry.height],
        },
        applied=True,
    )
    extra = (
        AssetInput(path=asset.path, input_index=1, loop="stream", trim=context.input_duration),
    )
    return composite_plan(context, graph, geometry, (entry,), extra_inputs=extra)


def _asset_manifest(asset: AssetRecord) -> dict[str, Any]:
    """Describe one selected background in the manifest."""
    return {
        "id": asset.asset_id,
        "sha256": asset.sha256,
        "duration": round(asset.duration, 6),
        "width": asset.info.width,
        "height": asset.info.height,
        "pix_fmt": asset.pix_fmt,
    }


def _self_blur_plan(
    context: EffectContext,
    params: PipCompositeParams,
    rng: Random,
) -> EffectPlan:
    """Build a SELF-BLUR stage from the clip itself without any asset input.

    The draw order is fixed to ``zoom``, ``blur_sigma`` and ``scale`` so the
    same seed, copy index and attempt always produce the same graph. Skip,
    scale, position and orientation pools are deliberately not consumed: the
    mode always applies and only the range fields shape its strength.
    """
    geometry = source_geometry(context)
    zoom = rng.uniform(params.pip_self_blur_zoom_min, params.pip_self_blur_zoom_max)
    blur_sigma = rng.uniform(
        params.pip_self_blur_blur_sigma_min,
        params.pip_self_blur_blur_sigma_max,
    )
    scale = rng.uniform(params.pip_self_blur_scale_min, params.pip_self_blur_scale_max)
    graph = _self_blur_graph(geometry, zoom=zoom, blur_sigma=blur_sigma, scale=scale)
    entry = AppliedEffect(
        name="pip_composite",
        params={
            "mode": "self_blur",
            "zoom": round(zoom, 6),
            "blur_sigma": round(blur_sigma, 6),
            "scale": round(scale, 6),
            "geometry": [geometry.width, geometry.height],
        },
        applied=True,
    )
    return composite_plan(context, graph, geometry, (entry,))


def _self_blur_graph(
    geometry: Geometry,
    *,
    zoom: float,
    blur_sigma: float,
    scale: float,
) -> str:
    """Build the split background and sharp inset graph ending in ``[vout2]``."""
    width, height = geometry.width, geometry.height
    bg_w = ceil_even(max(width + 2, round(width * zoom)))
    bg_h = ceil_even(max(height + 2, round(height * zoom)))
    fg_w, fg_h = even_size(
        max(2, round(width * scale)),
        max(2, round(height * scale)),
    )
    sigma = clamp_blur_radius(width, height, blur_sigma)
    return (
        f"[vin]split=2[bgsrc][fgsrc];"
        f"[bgsrc]scale={bg_w}:{bg_h}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},gblur=sigma={sigma:.6f}[bg];"
        f"[fgsrc]scale={fg_w}:{fg_h}:flags=bicubic,setsar=1[fg];"
        f"[bg][fg]overlay=(main_w-overlay_w)/2:(main_h-overlay_h)/2,"
        f"format=yuv420p[vout2]"
    )


def _graph(
    context: EffectContext,
    mode: PipMode,
    position: PipPosition | None,
    orientation: SplitOrientation | None,
    scale: float,
    geometry: Geometry,
) -> str:
    """Build the pip or split-screen graph ending in ``[vout2]``."""
    duration = context.input_duration
    fps = context.source.fps
    if mode == "split_screen":
        return _split_graph(geometry, orientation or "horizontal", duration, fps)
    target = position or "center"
    return _pip_graph(geometry, target, scale, duration, fps)


def _pip_graph(
    geometry: Geometry,
    position: PipPosition,
    scale: float,
    duration: float,
    fps: float,
) -> str:
    """Build one inset over a background ending in ``[vout2]``."""
    pip_w, pip_h = even_size(
        max(2, int(geometry.width * scale)),
        max(2, int(geometry.height * scale)),
    )
    x, y = _position_xy(position, geometry.width, geometry.height, pip_w, pip_h)
    return (
        f"[1:v]scale={geometry.width}:{geometry.height}:flags=bicubic,"
        f"setsar=1,fps={fps:.6f}[bg];"
        f"[vin]scale={pip_w}:{pip_h}:flags=bicubic,setsar=1[pip];"
        f"[bg][pip]overlay={x}:{y}:eof_action=pass,"
        f"trim=duration={duration:.6f},setpts=PTS-STARTPTS[vout2]"
    )


def _split_graph(
    geometry: Geometry,
    orientation: SplitOrientation,
    duration: float,
    fps: float,
) -> str:
    """Build an exact even split screen ending in ``[vout2]``."""
    if orientation == "horizontal":
        first_w, second_w = _even_halves(geometry.width)
        bg_w, bg_h = first_w, geometry.height
        main_w, main_h = second_w, geometry.height
        stack = "hstack=inputs=2"
        stacked = (first_w + second_w, geometry.height)
    else:
        first_h, second_h = _even_halves(geometry.height)
        bg_w, bg_h = geometry.width, first_h
        main_w, main_h = geometry.width, second_h
        stack = "vstack=inputs=2"
        stacked = (geometry.width, first_h + second_h)
    fit = ""
    if stacked != (geometry.width, geometry.height):
        fit = f",scale={geometry.width}:{geometry.height}:flags=bicubic,setsar=1"
    return (
        f"[1:v]scale={bg_w}:{bg_h}:flags=bicubic,setsar=1,"
        f"fps={fps:.6f}[bg];"
        f"[vin]scale={main_w}:{main_h}:flags=bicubic,setsar=1[main];"
        f"[bg][main]{stack}{fit},trim=duration={duration:.6f},"
        f"setpts=PTS-STARTPTS[vout2]"
    )


def _even_halves(dimension: int) -> tuple[int, int]:
    """Split a dimension into two even parts, scaling back below four pixels."""
    first = even_dimension(dimension // 2)
    second = dimension - first
    if second >= 2:
        return first, second
    return 2, 2


def _position_xy(
    position: PipPosition,
    main_w: int,
    main_h: int,
    pip_w: int,
    pip_h: int,
) -> tuple[int, int]:
    """Return the top-left inset coordinates with a non-negative clamp."""
    if position == "top_left":
        return 0, 0
    if position == "top_right":
        return max(0, main_w - pip_w), 0
    if position == "bottom_left":
        return 0, max(0, main_h - pip_h)
    if position == "bottom_right":
        return max(0, main_w - pip_w), max(0, main_h - pip_h)
    return max(0, (main_w - pip_w) // 2), max(0, (main_h - pip_h) // 2)


def _skipped(
    context: EffectContext,
    params: PipCompositeParams,
    reason: str,
    extra: Mapping[str, object],
) -> EffectPlan:
    """Return an explicit skip plan with the resolved selection in the manifest."""
    return skipped_effect_plan(context, "pip_composite", params, reason, **extra)
