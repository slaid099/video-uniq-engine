"""Camera-like effects: zoom breathing, jitter and rotation wobble."""

from __future__ import annotations

import math
import random

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    skip_plan,
    source_geometry,
    video_plan,
)
from video_uniq_engine.schemas.effect.params import (
    CameraJitterParams,
    RotationWobbleParams,
    ZoomBreathingParams,
)
from video_uniq_engine.utils.geometry import (
    ceil_even,
    clamp_crop_expr,
    rotation_cover_scale,
)

__all__ = [
    "SEED_CAMERA_JITTER",
    "SEED_ROTATION_WOBBLE",
    "SEED_ZOOM_BREATHING",
    "generate_segments",
    "plan_camera_jitter",
    "plan_rotation_wobble",
    "plan_zoom_breathing",
]

SEED_ZOOM_BREATHING = 800
SEED_CAMERA_JITTER = 801
SEED_ROTATION_WOBBLE = 802


def generate_segments(
    duration: float,
    duration_min: float,
    duration_max: float,
    gap_min: float,
    gap_max: float,
    rng: random.Random,
) -> list[tuple[float, float]]:
    """Generate donor-style active segments separated by random gaps."""
    segments: list[tuple[float, float]] = []
    if duration <= 0 or duration_max <= 0:
        return segments
    cursor = rng.uniform(0, min(gap_max, duration * 0.3))
    while cursor < duration:
        segment_end = min(cursor + rng.uniform(duration_min, duration_max), duration)
        if segment_end - cursor >= 0.1:
            segments.append((cursor, segment_end))
        next_cursor = segment_end + rng.uniform(gap_min, gap_max)
        if next_cursor <= cursor:
            break
        cursor = next_cursor
    return segments


def plan_zoom_breathing(context: EffectContext, params: ZoomBreathingParams) -> EffectPlan:
    """Plan cosine zoom bumps with pauses and a moving crop centre."""
    geometry = source_geometry(context)
    duration = context.input_duration
    rng = effect_rng(context.seed, "zoom_breathing")
    segments = generate_segments(
        duration,
        duration * params.zoom_breathing_duration_intensity_min,
        duration * params.zoom_breathing_duration_intensity_max,
        duration * params.zoom_breathing_gap_intensity_min,
        duration * params.zoom_breathing_gap_intensity_max,
        rng,
    )
    if duration <= 0 or not segments:
        return skip_plan(context, geometry)
    scale_parts: list[str] = []
    x_parts: list[str] = []
    y_parts: list[str] = []
    for start, end in segments:
        depth = (
            rng.uniform(
                params.zoom_breathing_depth_min,
                params.zoom_breathing_depth_max,
            )
            / 100.0
        )
        center_x = rng.uniform(
            params.zoom_breathing_center_x_min,
            params.zoom_breathing_center_x_max,
        )
        center_y = rng.uniform(
            params.zoom_breathing_center_y_min,
            params.zoom_breathing_center_y_max,
        )
        segment = end - start
        active = f"between(t,{start:.6f},{end:.6f})"
        bump = f"sin(PI*(t-{start:.6f})/{segment:.6f})"
        scale_parts.append(f"{active}*{depth:.6f}*{bump}")
        x_parts.append(f"{active}*{center_x:.6f}*(iw-out_w)*{bump}")
        y_parts.append(f"{active}*{center_y:.6f}*(ih-out_h)*{bump}")
    scale_expr = "1+" + "+".join(scale_parts)
    x_expr = "(iw-out_w)/2+" + "+".join(x_parts)
    y_expr = "(ih-out_h)/2+" + "+".join(y_parts)
    graph = (
        f"[vin]scale=w='trunc(iw*({scale_expr})/2)*2':"
        f"h='trunc(ih*({scale_expr})/2)*2':eval=frame,"
        f"crop='{clamp_crop_expr(geometry.width)}':"
        f"'{clamp_crop_expr(geometry.height, axis='h')}'"
        f":'{x_expr}':'{y_expr}'[vout]"
    )
    return video_plan(context, graph, geometry)


def plan_camera_jitter(context: EffectContext, params: CameraJitterParams) -> EffectPlan:
    """Plan sine jitter inside an overscan so no frame edge is exposed."""
    geometry = source_geometry(context)
    duration = context.input_duration
    rng = effect_rng(context.seed, "camera_jitter")
    segments = generate_segments(
        duration,
        duration * params.camera_jitter_duration_intensity_min,
        duration * params.camera_jitter_duration_intensity_max,
        duration * params.camera_jitter_gap_intensity_min,
        duration * params.camera_jitter_gap_intensity_max,
        rng,
    )
    if duration <= 0 or not segments:
        return skip_plan(context, geometry)
    margin = max(2, math.ceil(params.camera_jitter_amplitude_max) + 1)
    x_parts: list[str] = []
    y_parts: list[str] = []
    for start, end in segments:
        amplitude_x = rng.uniform(
            params.camera_jitter_amplitude_min,
            params.camera_jitter_amplitude_max,
        )
        amplitude_y = rng.uniform(
            params.camera_jitter_amplitude_min,
            params.camera_jitter_amplitude_max,
        )
        frequency_x = rng.uniform(params.camera_jitter_freq_min, params.camera_jitter_freq_max)
        frequency_y = rng.uniform(params.camera_jitter_freq_min, params.camera_jitter_freq_max)
        phase_x = rng.uniform(0, 2 * math.pi)
        phase_y = rng.uniform(0, 2 * math.pi)
        active = f"between(t,{start:.6f},{end:.6f})"
        x_parts.append(f"{active}*{amplitude_x:.2f}*(sin(t*{frequency_x:.3f}+{phase_x:.3f})+1)/2")
        y_parts.append(f"{active}*{amplitude_y:.2f}*(cos(t*{frequency_y:.3f}+{phase_y:.3f})+1)/2")
    scale = 1.0 + 2.0 * margin / min(geometry.width, geometry.height)
    scaled_width = ceil_even(math.ceil(geometry.width * scale))
    scaled_height = ceil_even(math.ceil(geometry.height * scale))
    x_expr = f"{margin}+" + "+".join(x_parts)
    y_expr = f"{margin}+" + "+".join(y_parts)
    graph = (
        f"[vin]scale={scaled_width}:{scaled_height},"
        f"crop='{clamp_crop_expr(geometry.width)}':"
        f"'{clamp_crop_expr(geometry.height, axis='h')}'"
        f":'{x_expr}':'{y_expr}'[vout]"
    )
    return video_plan(context, graph, geometry)


def plan_rotation_wobble(
    context: EffectContext,
    params: RotationWobbleParams,
) -> EffectPlan:
    """Plan a wobble rotation with a constant worst-case cover scale."""
    geometry = source_geometry(context)
    duration = context.input_duration
    rng = effect_rng(context.seed, "rotation_wobble")
    segments = generate_segments(
        duration,
        duration * params.rotation_wobble_duration_intensity_min,
        duration * params.rotation_wobble_duration_intensity_max,
        duration * params.rotation_wobble_gap_intensity_min,
        duration * params.rotation_wobble_gap_intensity_max,
        rng,
    )
    if duration <= 0 or not segments:
        return skip_plan(context, geometry)
    angle_parts: list[str] = []
    max_depth = 0.0
    for start, end in segments:
        depth = rng.uniform(
            params.rotation_wobble_depth_min,
            params.rotation_wobble_depth_max,
        )
        max_depth = max(max_depth, abs(depth))
        radians = math.radians(depth)
        segment = end - start
        active = f"between(t,{start:.6f},{end:.6f})"
        bump = f"sin(PI*(t-{start:.6f})/{segment:.6f})"
        angle_parts.append(f"{active}*{radians:.9f}*{bump}")
    if max_depth == 0.0:
        return skip_plan(context, geometry)
    cover = rotation_cover_scale(geometry.width, geometry.height, max_depth)
    scaled_width = ceil_even(math.ceil(geometry.width * cover) + 2)
    scaled_height = ceil_even(math.ceil(geometry.height * cover) + 2)
    angle_expr = "+".join(angle_parts)
    graph = (
        f"[vin]scale={scaled_width}:{scaled_height},"
        f"rotate='{angle_expr}':fillcolor=black@0,"
        f"crop={geometry.width}:{geometry.height}:(iw-{geometry.width})/2:"
        f"(ih-{geometry.height})/2[vout]"
    )
    return video_plan(context, graph, geometry)
