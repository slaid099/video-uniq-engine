"""Source-derived ghost composite: a translucent clone under the main video.

Three donor modes share one graph shape: the main frame is split into a
foreground copy and a background copy, the background is transformed, the
foreground gets an alpha plane, and the foreground is overlaid on the
background. The effect never adds an external input; it only changes pixels,
keeps the main duration and keeps the audio stream for the composer.
"""

from __future__ import annotations

from random import Random
from typing import Any

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    composite_plan,
    input_geometry,
    skipped_effect_plan,
    source_geometry,
)
from video_uniq_engine.schemas.effect.compositing_params import GhostCompositeParams, GhostMode
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = ["SEED_GHOST_COMPOSITE", "plan_ghost_composite"]

SEED_GHOST_COMPOSITE = 1100


def plan_ghost_composite(
    context: EffectContext,
    params: GhostCompositeParams,
) -> EffectPlan:
    """Plan a self-composite stage with a deterministic mode, skip and draw."""
    rng = effect_rng(context.seed, "ghost_composite")
    mode: GhostMode
    if params.ghost_composite_mode is None:
        mode = rng.choice(params.ghost_composite_mode_pool)
    else:
        mode = params.ghost_composite_mode
    skip_probability = rng.uniform(
        params.ghost_composite_skip_min,
        params.ghost_composite_skip_max,
    )
    roll = rng.random()
    if roll < skip_probability:
        return _skipped(context, params, mode, skip_probability, roll)
    opacity = rng.uniform(
        params.ghost_composite_opacity_min,
        params.ghost_composite_opacity_max,
    )
    details = _draw_mode(params, mode, rng, opacity)
    geometry = source_geometry(context)
    graph = _graph(context, mode, geometry, details)
    entry = AppliedEffect(
        name="ghost_composite",
        params={
            **params.model_dump(mode="json"),
            "mode": mode,
            "skip_probability": round(skip_probability, 6),
            "roll": round(roll, 6),
            "geometry": [geometry.width, geometry.height],
            **details,
        },
        applied=True,
    )
    return composite_plan(context, graph, geometry, (entry,))


def _draw_mode(
    params: GhostCompositeParams,
    mode: GhostMode,
    rng: Random,
    opacity: float,
) -> dict[str, Any]:
    """Draw only the parameters the selected mode consumes."""
    details: dict[str, Any] = {"opacity": round(opacity, 6)}
    if mode == "blurred_clone":
        details["blur_sigma"] = round(
            rng.uniform(
                params.ghost_composite_blur_sigma_min,
                params.ghost_composite_blur_sigma_max,
            ),
            6,
        )
    elif mode == "shifted_clone":
        details["shift_x"] = round(
            rng.uniform(params.ghost_composite_shift_x_min, params.ghost_composite_shift_x_max),
            6,
        )
        details["shift_y"] = round(
            rng.uniform(params.ghost_composite_shift_y_min, params.ghost_composite_shift_y_max),
            6,
        )
        details["shift_scale"] = round(
            rng.uniform(
                params.ghost_composite_shift_scale_min,
                params.ghost_composite_shift_scale_max,
            ),
            6,
        )
    else:
        details["solid_color"] = rng.choice(params.ghost_composite_solid_color_pool)
    return details


def _graph(
    context: EffectContext,
    mode: GhostMode,
    geometry: Geometry,
    details: dict[str, Any],
) -> str:
    """Build the split, transform, alpha and overlay graph ending in ``[vout2]``."""
    current = input_geometry(context)
    prefix = ""
    source = "[vin]"
    if (current.width, current.height) != (geometry.width, geometry.height):
        prefix = f"[vin]crop={geometry.width}:{geometry.height}[gmain];"
        source = "[gmain]"
    parts = [
        f"{source}split=2[gfg0][gbg0]",
        _background(mode, details, geometry),
        f"[gfg0]format=yuva420p,colorchannelmixer=aa={details['opacity']:.6f}[gfg]",
        "[gbg][gfg]overlay=shortest=0[vout2]",
    ]
    return prefix + ";".join(parts)


def _background(mode: GhostMode, details: dict[str, Any], geometry: Geometry) -> str:
    """Return the mode-specific background branch ending in ``[gbg]``."""
    if mode == "blurred_clone":
        return f"[gbg0]gblur=sigma={details['blur_sigma']:.6f}[gbg]"
    if mode == "shifted_clone":
        scale = details["shift_scale"]
        shift_x = details["shift_x"]
        shift_y = details["shift_y"]
        crop = (
            f"crop=w='max(2,iw/{scale:.6f})':h='max(2,ih/{scale:.6f})':"
            f"x='max(0,min(iw-ow,(iw-ow)/2+{shift_x:.6f}))':"
            f"y='max(0,min(ih-oh,(ih-oh)/2+{shift_y:.6f}))'"
        )
        resize = f"scale={geometry.width}:{geometry.height}:flags=bicubic"
        return f"[gbg0]{crop},{resize}[gbg]"
    color = details["solid_color"]
    return f"[gbg0]drawbox=x=0:y=0:w=iw:h=ih:color={color}:t=fill[gbg]"


def _skipped(
    context: EffectContext,
    params: GhostCompositeParams,
    mode: GhostMode,
    skip_probability: float,
    roll: float,
) -> EffectPlan:
    """Return an explicit skip plan; an odd frame still normalizes to even."""
    return skipped_effect_plan(
        context,
        "ghost_composite",
        params,
        "probability_skip",
        mode=mode,
        skip_probability=round(skip_probability, 6),
        roll=round(roll, 6),
    )
