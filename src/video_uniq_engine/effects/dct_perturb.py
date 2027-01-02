"""Planning for the streaming DCT perturbation pre-pass.

The donor effect is a pre-pass, not a filter: it decodes raw frames, perturbs
block coefficients in NumPy and encodes the result before the normal graph.
Planning resolves every random decision once so the manifest and the pipe use
the same values. Probability skip, a frame smaller than one block and a zero
strength are explicit no-ops with a reason, never a silent passthrough.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from video_uniq_engine.effects.dct_math import hf_mask
from video_uniq_engine.effects.filter_graph import compose_pixel_graph, pixel_prefix
from video_uniq_engine.effects.lut3d import normalize_matrix, normalize_range
from video_uniq_engine.effects.params import effect_rng, effect_seed
from video_uniq_engine.effects.plan import (
    EffectContext,
    input_geometry,
    skip_plan,
    source_geometry,
)
from video_uniq_engine.schemas.effect.models import DctPrepass, EffectPlan
from video_uniq_engine.schemas.effect.params import DctPerturbParams
from video_uniq_engine.schemas.qc.models import Geometry, OutputColor, QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "DCT_NAME",
    "DCT_SKIP_CHANNEL",
    "DCT_SKIP_EMPTY",
    "DCT_SKIP_SMALL",
    "DCT_SKIP_ZERO",
    "plan_dct_perturb",
]

DCT_NAME = "dct_perturb"
DCT_SKIP_CHANNEL = "channel_skip"
DCT_SKIP_EMPTY = "empty_mask"
DCT_SKIP_SMALL = "source_too_small"
DCT_SKIP_ZERO = "zero_strength"


def plan_dct_perturb(context: EffectContext, params: DctPerturbParams) -> EffectPlan:
    """Plan the DCT pre-pass or one of its explicit no-op branches.

    The pipe always decodes the source frame, so its block-aligned crop comes
    from the source display size. When a class prefix precedes the effect, the
    prefix alone turns that pre-pass output into the class frame.
    """
    source_frame = Geometry(
        width=context.source.display_width,
        height=context.source.display_height,
    )
    rng = effect_rng(context.seed, DCT_NAME)
    skip_threshold = rng.uniform(
        params.dct_perturb_channel_skip_min,
        params.dct_perturb_channel_skip_max,
    )
    roll = rng.random()
    resolved: dict[str, Any] = {
        "skip_threshold": _round(skip_threshold),
        "roll": _round(roll),
    }
    if roll < skip_threshold:
        return _skip(context, params, resolved, DCT_SKIP_CHANNEL)
    block_size = params.dct_perturb_block_size
    width = _even_block_dimension(source_frame.width, block_size)
    height = _even_block_dimension(source_frame.height, block_size)
    if width == 0 or height == 0:
        return _skip(context, params, resolved, DCT_SKIP_SMALL)
    strength = rng.uniform(
        params.dct_perturb_strength_min,
        params.dct_perturb_strength_max,
    )
    freq_threshold = rng.uniform(
        params.dct_perturb_freq_threshold_min,
        params.dct_perturb_freq_threshold_max,
    )
    resolved.update(
        {
            "block_size": block_size,
            "strength": _round(strength),
            "freq_threshold": _round(freq_threshold),
            "width": width,
            "height": height,
        }
    )
    if strength <= 0.0:
        return _skip(context, params, resolved, DCT_SKIP_ZERO)
    if not hf_mask(block_size, freq_threshold).any():
        return _skip(context, params, resolved, DCT_SKIP_EMPTY)
    return _applied(context, params, resolved, block_size, strength, freq_threshold, width, height)


def _applied(
    context: EffectContext,
    params: DctPerturbParams,
    resolved: dict[str, Any],
    block_size: int,
    strength: float,
    freq_threshold: float,
    width: int,
    height: int,
) -> EffectPlan:
    """Build the active pre-pass plan and its manifest entry."""
    seed = effect_seed(context.seed, DCT_NAME)
    cropped = Geometry(width=width, height=height)
    output = input_geometry(context) if context.geometry is not None else cropped
    resolved["seed"] = seed
    prepass = DctPrepass(
        block_size=block_size,
        strength=strength,
        freq_threshold=freq_threshold,
        seed=seed,
        width=width,
        height=height,
        fps=context.source.fps,
        video_duration=context.source.timeline_duration,
        has_audio=context.has_audio,
        input_matrix=normalize_matrix(context.source.colorspace),
        input_range=normalize_range(context.source.color_range),
    )
    entry = AppliedEffect(
        name=DCT_NAME,
        params={**params.model_dump(mode="json"), **resolved},
        applied=True,
    )
    return EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=context.input_duration,
        geometry=output,
        qc_profile=QcProfile(expected_geometry=output, output_color=OutputColor()),
        prepass_dct=prepass,
        applied_effects=(entry,),
    )


def _skip(
    context: EffectContext,
    params: DctPerturbParams,
    resolved: dict[str, Any],
    reason: str,
) -> EffectPlan:
    """Build a reasoned no-op plan that keeps the canonical color contract."""
    entry = AppliedEffect(
        name=DCT_NAME,
        params={**params.model_dump(mode="json"), **resolved},
        applied=False,
        reason=reason,
    )
    target = input_geometry(context) if context.geometry is not None else source_geometry(context)
    current = input_geometry(context)
    filters = []
    if (current.width, current.height) != (target.width, target.height):
        filters.append(f"crop={target.width}:{target.height}")
    graph = compose_pixel_graph(pixel_prefix(context), filters)
    return replace(
        skip_plan(context, target),
        filter_complex=graph,
        qc_profile=QcProfile(expected_geometry=target, output_color=OutputColor()),
        applied_effects=(entry,),
    )


def _even_block_dimension(value: int, block_size: int) -> int:
    """Return the largest block-aligned even size not above ``value``.

    An even block size always produces an even dimension. An odd block size
    needs an even block count, so one block is dropped only in that case.
    """
    blocks = value // block_size
    if blocks == 0:
        return 0
    if block_size % 2 != 0 and blocks % 2 != 0:
        blocks -= 1
    return blocks * block_size


def _round(value: float) -> float:
    """Round a manifest value to the pipe precision."""
    return round(value, 6)
