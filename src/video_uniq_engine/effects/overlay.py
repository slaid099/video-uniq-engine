"""External-video overlay with black-key, transforms and bounded looping.

The effect consumes one external video from a manifest or a root-bounded asset
pool. An overlay generated on a nearly black background is keyed with ``chromakey``
before any hue change; an overlay with its own alpha plane is never keyed, so
the donor alpha survives. The overlay is shorter than the main video in the
common case, so looping is capped: a bounded ping-pong split for up to
``MAX_PING_PONG_SEGMENTS`` cycles, a streaming input loop for longer videos,
and an explicit error above ``MAX_LOOP_REPEATS``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from random import Random
from typing import Any, Literal

from video_uniq_engine.effects.config import (
    OVERLAY_EXTENSIONS,
    AssetChoice,
    AssetRecord,
    choose_asset,
)
from video_uniq_engine.effects.overlay_graph import build_overlay_graph, overlay_target_size
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    composite_plan,
    skipped_effect_plan,
    source_geometry,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.compositing_models import OverlayDraw, OverlayLoop
from video_uniq_engine.schemas.effect.compositing_params import BlendMode, OverlayParams
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.schemas.result.models import AppliedEffect
from video_uniq_engine.utils.ffmpeg import pix_fmt_has_alpha

__all__ = [
    "MAX_LOOP_REPEATS",
    "MAX_PING_PONG_SEGMENTS",
    "SEED_OVERLAY",
    "plan_overlay",
]

SEED_OVERLAY = 500
MAX_PING_PONG_SEGMENTS = 8
MAX_LOOP_REPEATS = 1000
_MAX_REVERSE_BYTES = 512 * 1024 * 1024
_REVERSE_BYTES_PER_PIXEL = 2.5


def plan_overlay(context: EffectContext, params: OverlayParams) -> EffectPlan:
    """Plan one external overlay with a deterministic asset and transform set."""
    pool = context.overlay_pool
    if pool is not None:
        rng = random.Random(f"overlay:{context.seed}:{context.profile_id or ''}")
    else:
        rng = effect_rng(context.seed, "overlay")
    blend = _blend_mode(params, rng)
    probability = rng.uniform(params.overlay_probability_min, params.overlay_probability_max)
    roll = rng.random()
    manifest_sha256 = pool.manifest_sha256 if pool is not None else None
    skip_manifest = {
        "blend": blend,
        "probability": round(probability, 6),
        "roll": round(roll, 6),
        "asset_id": None,
        "asset_sha256": None,
        "manifest_sha256": manifest_sha256,
        "decision": "skip",
    }
    if roll > probability:
        return _skipped(context, params, "probability_skip", skip_manifest)
    if pool is not None:
        asset = pool.assets[rng.randrange(len(pool.assets))]
        choice = AssetChoice(asset=asset, reason=None)
    else:
        choice = choose_asset(params.overlay_dir, rng=rng, extensions=OVERLAY_EXTENSIONS)
    if choice.asset is None:
        reason = choice.reason or "asset_missing"
        if params.overlay_require_asset:
            raise EngineError("asset_required", f"overlay asset is required: {reason}")
        return _skipped(context, params, reason, skip_manifest)
    asset = choice.asset
    draw = _draw_values(params, rng, blend, probability, roll)
    geometry = source_geometry(context)
    loop = _loop_plan(context, params, draw, asset, geometry)
    graph, extra = build_overlay_graph(context, params, draw, asset, geometry, loop)
    resolved = _resolved(draw, asset, geometry, loop, params)
    resolved["manifest_sha256"] = manifest_sha256
    resolved["decision"] = "apply"
    entry = AppliedEffect(
        name="overlay",
        params={**params.model_dump(mode="json"), **resolved},
        applied=True,
    )
    return composite_plan(context, graph, geometry, (entry,), extra_inputs=extra)


def _draw_values(
    params: OverlayParams,
    rng: Random,
    blend: BlendMode,
    probability: float,
    roll: float,
) -> OverlayDraw:
    """Replay the donor asset-first draw order for one overlay stage."""
    rotation = rng.choice(params.overlay_rotation_pool)
    hflip = rng.random() < rng.uniform(
        params.overlay_flip_horizontal_probability_min,
        params.overlay_flip_horizontal_probability_max,
    )
    vflip = rng.random() < rng.uniform(
        params.overlay_flip_vertical_probability_min,
        params.overlay_flip_vertical_probability_max,
    )
    hue = _hue(params, rng)
    scale = rng.uniform(params.overlay_scale_min, params.overlay_scale_max)
    opacity = rng.uniform(params.overlay_opacity_min, params.overlay_opacity_max)
    speed = rng.uniform(params.overlay_speed_min, params.overlay_speed_max)
    reverse = False
    if params.overlay_reverse_enabled:
        chance = rng.uniform(
            params.overlay_reverse_probability_min,
            params.overlay_reverse_probability_max,
        )
        reverse = rng.random() < chance
    offset_x = offset_y = 0.0
    if params.overlay_position == "random_offset":
        offset_x = rng.uniform(-0.1, 0.1)
        offset_y = rng.uniform(-0.1, 0.1)
    return OverlayDraw(
        blend=blend,
        probability=probability,
        roll=roll,
        rotation=rotation,
        hflip=hflip,
        vflip=vflip,
        hue=hue,
        scale=scale,
        opacity=opacity,
        speed=speed,
        reverse=reverse,
        offset_x=offset_x,
        offset_y=offset_y,
    )


def _blend_mode(params: OverlayParams, rng: Random) -> BlendMode:
    """Pick the blend mode without consuming the stream for a one-mode pool."""
    if not params.overlay_blend_mode_enabled or params.overlay_blend_mode_pool == ("normal",):
        return "normal"
    return rng.choice(params.overlay_blend_mode_pool)


def _hue(params: OverlayParams, rng: Random) -> float | None:
    """Draw a hue shift, consuming the donor stream even when disabled."""
    if params.overlay_hue_shift_enabled:
        return rng.uniform(params.overlay_hue_shift_min, params.overlay_hue_shift_max)
    rng.randint(int(params.overlay_hue_shift_min), int(params.overlay_hue_shift_max))
    return None


def _loop_plan(
    context: EffectContext,
    params: OverlayParams,
    draw: OverlayDraw,
    asset: AssetRecord,
    geometry: Geometry,
) -> OverlayLoop:
    """Resolve a bounded loop policy for the overlay/main duration ratio."""
    duration = context.input_duration
    speed = draw.speed if draw.speed > 0 else 1.0
    effective = asset.duration / speed
    if effective <= 0:
        raise EngineError("asset_invalid", "overlay asset has no usable duration")
    frame_bytes = _reverse_frame_bytes(params, draw, geometry)
    if effective >= duration:
        return _plain_loop(draw, asset, frame_bytes, duration, effective)
    if not params.overlay_loop_enabled:
        return _plain_loop(draw, asset, frame_bytes, min(effective, duration), effective)
    repeats = math.ceil(duration / effective)
    if repeats <= MAX_PING_PONG_SEGMENTS and params.overlay_ping_pong:
        branches = (repeats + 1) // 2
        if _reverse_fits(asset, draw, frame_bytes, window=effective, branches=branches):
            return OverlayLoop("ping_pong", segments=repeats)
    if repeats > MAX_LOOP_REPEATS:
        raise EngineError(
            "overlay_loop_limit",
            f"overlay loop would need {repeats} repeats; limit is {MAX_LOOP_REPEATS}",
        )
    # A stream-looped input never reaches EOF, so a reverse buffer cannot flush;
    # the streaming fallback keeps the drawn speed and drops reverse by design.
    skipped = _stream_skip_reason(draw, params, repeats)
    return OverlayLoop("stream", trim=duration, reverse=False, reverse_skipped=skipped)


def _plain_loop(
    draw: OverlayDraw,
    asset: AssetRecord,
    frame_bytes: float,
    trim: float,
    effective: float,
) -> OverlayLoop:
    """Return a no-loop policy that trims its reverse window before buffering."""
    window = min(effective, trim)
    allowed = draw.reverse and _reverse_fits(
        asset,
        draw,
        frame_bytes,
        window=window,
        branches=1,
    )
    skipped: Literal["reverse_memory_budget"] | None = (
        "reverse_memory_budget" if draw.reverse and not allowed else None
    )
    return OverlayLoop("none", trim=trim, reverse=allowed, reverse_skipped=skipped)


def _stream_skip_reason(
    draw: OverlayDraw,
    params: OverlayParams,
    repeats: int,
) -> Literal["reverse_memory_budget", "stream_loop"] | None:
    """Name why the stream fallback carries no reverse branch."""
    if repeats <= MAX_PING_PONG_SEGMENTS and params.overlay_ping_pong:
        return "reverse_memory_budget"
    return "stream_loop" if draw.reverse else None


def _reverse_frame_bytes(
    params: OverlayParams,
    draw: OverlayDraw,
    geometry: Geometry,
) -> float:
    """Estimate the bytes of one buffered yuva420p overlay frame."""
    target_w, _, crop_h, _ = overlay_target_size(params, draw, geometry)
    return target_w * crop_h * _REVERSE_BYTES_PER_PIXEL


def _reverse_fits(
    asset: AssetRecord,
    draw: OverlayDraw,
    frame_bytes: float,
    *,
    window: float,
    branches: int,
) -> bool:
    """Return whether the reverse buffer stays inside the memory budget.

    The graph trims the used window before ``reverse``, so the buffer holds
    only that window. ``setpts`` changes frame timing but not the frame count,
    therefore speed scales how many source frames the output window covers.
    """
    speed = draw.speed if draw.speed > 0 else 1.0
    fps = asset.info.fps or asset.info.nominal_fps or 30.0
    frames = min(asset.duration * fps, window * fps * speed)
    buffered = math.ceil(frames) * max(1, branches)
    return buffered * frame_bytes <= _MAX_REVERSE_BYTES


def _resolved(
    draw: OverlayDraw,
    asset: AssetRecord,
    geometry: Geometry,
    loop: OverlayLoop,
    params: OverlayParams,
) -> dict[str, Any]:
    """Build the manifest values that describe the planned graph."""
    return {
        "asset_id": asset.asset_id,
        "asset_sha256": asset.sha256,
        "asset": {
            "id": asset.asset_id,
            "sha256": asset.sha256,
            "duration": round(asset.duration, 6),
            "width": asset.info.width,
            "height": asset.info.height,
            "pix_fmt": asset.pix_fmt,
        },
        "probability": round(draw.probability, 6),
        "roll": round(draw.roll, 6),
        "blend": draw.blend,
        "position": params.overlay_position,
        "rotation": draw.rotation,
        "hflip": draw.hflip,
        "vflip": draw.vflip,
        "hue": None if draw.hue is None else round(draw.hue, 6),
        "scale": round(draw.scale, 6),
        "speed": round(draw.speed, 6),
        "reverse": loop.reverse or loop.mode == "ping_pong",
        "reverse_skipped": loop.reverse_skipped,
        "opacity": round(draw.opacity, 6),
        "loop": loop.mode,
        "loop_segments": loop.segments,
        "geometry": [geometry.width, geometry.height],
        "keyed": params.overlay_chromakey_enabled and not pix_fmt_has_alpha(asset.pix_fmt),
    }


def _skipped(
    context: EffectContext,
    params: OverlayParams,
    reason: str,
    extra: Mapping[str, object],
) -> EffectPlan:
    """Return an explicit skip plan with the resolved draw in the manifest."""
    return skipped_effect_plan(context, "overlay", params, reason, **extra)
