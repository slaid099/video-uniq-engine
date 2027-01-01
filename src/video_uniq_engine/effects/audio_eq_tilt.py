"""Clean ``audio_eq_tilt``: a deterministic spectral tilt around one pivot.

The source track is split into a dry and a wet branch. The wet branch runs a
low shelf and a high shelf placed at the pivot: a positive tilt cuts the low
band by half the tilt and boosts the high band by the same amount, a negative
tilt swaps the signs, so the timbre moves from warm to bright without adding
noise, replacing the track or touching an external asset. The branches are
crossfaded at the drawn mix, the dry share keeps the original audible and
dominant, and the tail restores sample rate, layout and duration exactly.

The effect owns its RNG stream (``seed + 1570``) and is a normal audio effect,
not a pre-pass. A zero tilt is an exact identity: no filter is emitted.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from video_uniq_engine.effects.audio_draws import draw_gates
from video_uniq_engine.effects.audio_stage import channel_layout, plan_audio_stage
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_models import AudioDraw
from video_uniq_engine.schemas.effect.audio_params import AudioEqTiltParams
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "EFFECT_NAME",
    "EqTiltPlan",
    "draw_eq_tilt",
    "eq_tilt_graph",
    "plan_audio_eq_tilt",
]

EFFECT_NAME = "audio_eq_tilt"
_FALLBACK_SAMPLE_RATE = 48000
_SHELF_WIDTH_OCTAVES = 1.0
_LIMITER_LIMIT = 0.95


@dataclass(frozen=True)
class EqTiltPlan:
    """Resolved tilt, pivot and wet share of one spectral tilt stage."""

    tilt_db: float
    pivot_hz: float
    mix: float


def draw_eq_tilt(
    params: AudioEqTiltParams,
    rng: random.Random,
) -> tuple[AudioDraw, EqTiltPlan | None]:
    """Resolve both application gates, then the natural tilt values.

    ``probability`` and ``channel_skip`` are gates only: the first skips when
    ``roll >= probability``, the second when the skip roll falls below the
    threshold. Neither scales the tilt amount.
    """
    if not params.audio_eq_tilt_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default"), None
    probability, roll, skip_threshold, skip_roll, resolved = draw_gates(
        rng,
        probability_min=params.audio_eq_tilt_probability_min,
        probability_max=params.audio_eq_tilt_probability_max,
        channel_skip_min=params.audio_eq_tilt_channel_skip_min,
        channel_skip_max=params.audio_eq_tilt_channel_skip_max,
    )
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip"), None
    if skip_roll < skip_threshold:
        return AudioDraw(resolved=resolved, reason="channel_skip"), None
    plan = _draw_plan(params, rng)
    resolved.update(
        tilt_db=plan.tilt_db,
        pivot_hz=plan.pivot_hz,
        mix=plan.mix,
        audio="modify",
    )
    return AudioDraw(resolved=resolved, applied=True), plan


def _draw_plan(params: AudioEqTiltParams, rng: random.Random) -> EqTiltPlan:
    """Draw the natural tilt, pivot and wet share values."""
    tilt_db = round(
        rng.uniform(
            params.audio_eq_tilt_tilt_db_min,
            params.audio_eq_tilt_tilt_db_max,
        ),
        6,
    )
    pivot_hz = round(
        rng.uniform(
            params.audio_eq_tilt_pivot_hz_min,
            params.audio_eq_tilt_pivot_hz_max,
        ),
        6,
    )
    mix = round(
        rng.uniform(params.audio_eq_tilt_mix_min, params.audio_eq_tilt_mix_max),
        6,
    )
    return EqTiltPlan(tilt_db=tilt_db, pivot_hz=pivot_hz, mix=mix)


def plan_audio_eq_tilt(context: EffectContext, params: AudioEqTiltParams) -> EffectPlan:
    """Build the audio-only tilt stage, or an explicit skip for no audio."""
    data = params.model_dump(mode="json")
    if not context.has_audio or not context.source.has_audio:
        return plan_audio_stage(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="no_audio"),
            graph=None,
        )
    draw, tilt = draw_eq_tilt(
        params,
        effect_rng(context.seed, EFFECT_NAME),
    )
    entry = AppliedEffect(
        name=EFFECT_NAME,
        params={**data, **draw.resolved},
        applied=draw.applied,
        reason=draw.reason,
    )
    graph = None
    if tilt is not None and tilt.tilt_db != 0.0:
        graph = eq_tilt_graph(
            tilt,
            duration=context.input_duration,
            sample_rate=context.source.audio_sample_rate or _FALLBACK_SAMPLE_RATE,
            layout=channel_layout(
                context.source.audio_channel_layout,
                context.source.audio_channels,
            ),
        )
    return plan_audio_stage(context, entry, graph=graph)


def eq_tilt_graph(
    plan: EqTiltPlan,
    *,
    duration: float,
    sample_rate: int,
    layout: str,
) -> str:
    """Return the labeled shelf crossfade preserving rate, layout and length."""
    half = plan.tilt_db / 2.0
    low_gain = -half
    high_gain = half
    dry_gain = 1.0 - plan.mix
    return (
        f"[vin]null[vout];"
        f"[ain]aformat=sample_rates={sample_rate}:channel_layouts={layout},"
        "asplit=2[aeqwet][aeqdry];"
        f"[aeqwet]lowshelf=frequency={plan.pivot_hz:.6f}:gain={low_gain:.6f}:"
        f"width_type=o:width={_SHELF_WIDTH_OCTAVES:.6f},"
        f"highshelf=frequency={plan.pivot_hz:.6f}:gain={high_gain:.6f}:"
        f"width_type=o:width={_SHELF_WIDTH_OCTAVES:.6f},"
        f"volume={plan.mix:.6f}[aeqmix];"
        f"[aeqdry]volume={dry_gain:.6f}[aeqorig];"
        "[aeqorig][aeqmix]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit={_LIMITER_LIMIT:.6f}:level=0:latency=1,"
        f"apad,atrim=duration={duration:.6f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates={sample_rate}:channel_layouts={layout}[aout]"
    )
