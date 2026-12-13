"""Humanization effects: zoom jumps, gate weave and brightness flicker."""

from __future__ import annotations

import math
import random

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    input_geometry,
    skip_plan,
    source_geometry,
    video_plan,
)
from video_uniq_engine.schemas.effect.params import (
    BrightnessFlickerParams,
    GateWeaveParams,
    RandomZoomJumpsParams,
)
from video_uniq_engine.utils.geometry import ceil_even, clamp_crop_expr

__all__ = [
    "SEED_BRIGHTNESS_FLICKER",
    "SEED_GATE_WEAVE",
    "SEED_RANDOM_ZOOM_JUMPS",
    "generate_zoom_jump_positions",
    "plan_brightness_flicker",
    "plan_gate_weave",
    "plan_random_zoom_jumps",
]

SEED_RANDOM_ZOOM_JUMPS = 1110
SEED_GATE_WEAVE = 1120
SEED_BRIGHTNESS_FLICKER = 1130

_MIN_ZOOM_JUMP_DURATION = 3.0
_MIN_GATE_WEAVE_DURATION = 2.0
_MIN_FLICKER_DURATION = 2.0


def plan_random_zoom_jumps(
    context: EffectContext,
    params: RandomZoomJumpsParams,
) -> EffectPlan:
    """Plan donor-style mid-clip push-ins with an overscan crop."""
    geometry = source_geometry(context)
    if context.input_duration < _MIN_ZOOM_JUMP_DURATION:
        return skip_plan(context, geometry)
    rng = effect_rng(context.seed, "random_zoom_jumps")
    count = rng.randint(
        params.random_zoom_jumps_count_min,
        max(params.random_zoom_jumps_count_min, params.random_zoom_jumps_count_max),
    )
    factor = rng.uniform(
        params.random_zoom_jumps_factor_min,
        params.random_zoom_jumps_factor_max,
    )
    duration = rng.uniform(
        params.random_zoom_jumps_duration_min,
        params.random_zoom_jumps_duration_max,
    )
    positions = generate_zoom_jump_positions(rng, count, duration, context.input_duration)
    if not positions:
        return skip_plan(context, geometry)
    active = "+".join(f"between(t,{start:.6f},{end:.6f})" for start, end in positions)
    factor_expr = f"1+min(1,{active})*({factor - 1.0:.6f})"
    graph = (
        f"[vin]scale=w='trunc(iw*({factor_expr})/2)*2':"
        f"h='trunc(ih*({factor_expr})/2)*2':eval=frame,"
        f"crop='{clamp_crop_expr(geometry.width)}':"
        f"'{clamp_crop_expr(geometry.height, axis='h')}'"
        f":(iw-out_w)/2:(ih-out_h)/2[vout]"
    )
    return video_plan(context, graph, geometry)


def generate_zoom_jump_positions(
    rng: random.Random,
    count: int,
    duration: float,
    video_duration: float,
) -> tuple[tuple[float, float], ...]:
    """Generate donor mid-clip positions that never touch either edge."""
    low = max(duration, video_duration * 0.2)
    high = min(video_duration - duration, video_duration * 0.8)
    positions: list[tuple[float, float]] = []
    if high <= low:
        return ()
    for _ in range(count):
        start = rng.uniform(low, high)
        end = min(start + duration, video_duration)
        if end - start >= 0.05:
            positions.append((start, end))
    positions.sort()
    return tuple(positions)


def plan_gate_weave(context: EffectContext, params: GateWeaveParams) -> EffectPlan:
    """Plan per-frame random offsets inside an overscan, without black edges."""
    geometry = source_geometry(context)
    if context.input_duration < _MIN_GATE_WEAVE_DURATION:
        return skip_plan(context, geometry)
    rng = effect_rng(context.seed, "gate_weave")
    amplitude = rng.uniform(params.gate_weave_amplitude_min, params.gate_weave_amplitude_max)
    probability = rng.uniform(
        params.gate_weave_probability_min,
        params.gate_weave_probability_max,
    )
    if amplitude <= 0 or probability <= 0:
        return skip_plan(context, geometry)
    margin = max(2, math.ceil(amplitude) + 1)
    scale = 1.0 + 2.0 * margin / min(geometry.width, geometry.height)
    scaled_width = ceil_even(math.ceil(geometry.width * scale))
    scaled_height = ceil_even(math.ceil(geometry.height * scale))
    shift_x = (
        f"if(lt(random(0),{probability:.6f}),random(2)*{amplitude:.6f}-{amplitude / 2:.6f},0)+t*0"
    )
    shift_y = (
        f"if(lt(random(1),{probability:.6f}),random(3)*{amplitude:.6f}-{amplitude / 2:.6f},0)+t*0"
    )
    graph = (
        f"[vin]scale={scaled_width}:{scaled_height},"
        f"crop='{clamp_crop_expr(geometry.width)}':"
        f"'{clamp_crop_expr(geometry.height, axis='h')}'"
        f":'{margin}+{shift_x}':'{margin}+{shift_y}'[vout]"
    )
    return video_plan(context, graph, geometry)


def plan_brightness_flicker(
    context: EffectContext,
    params: BrightnessFlickerParams,
) -> EffectPlan:
    """Plan donor geq flicker and force the output back to ``yuv420p``."""
    geometry = source_geometry(context)
    if context.input_duration < _MIN_FLICKER_DURATION:
        return skip_plan(context, geometry)
    rng = effect_rng(context.seed, "brightness_flicker")
    amplitude = rng.uniform(
        params.brightness_flicker_amplitude_min,
        params.brightness_flicker_amplitude_max,
    )
    probability = rng.uniform(
        params.brightness_flicker_probability_min,
        params.brightness_flicker_probability_max,
    )
    if amplitude <= 0 or probability <= 0:
        return skip_plan(context, geometry)
    level = amplitude * 255 * 3
    lum = f"if(lt(random(N),{probability:.6f}),p(X,Y)+((random(N+1)-0.5)*{level:.6f}),p(X,Y))"
    graph = f"[vin]geq=lum='{lum}':cb='cb(X,Y)':cr='cr(X,Y)'"
    current = input_geometry(context)
    if (geometry.width, geometry.height) != (current.width, current.height):
        graph = f"{graph},crop={geometry.width}:{geometry.height}"
    graph = f"{graph},format=yuv420p[vout]"
    return video_plan(context, graph, geometry)
