"""Clean ``audio_chorus``: a deterministic modulated copy under the original.

The effect splits the source track, sends one branch through the stock FFmpeg
``chorus`` filter and mixes the wet copy below the untouched dry track at the
drawn ``0.1..0.5`` weight. Depth, rate and delay follow the natural chorus
window, so the original voice stays audible and dominant, no noise source,
external asset or wholesale replacement is involved, and the source track is
never removed.

The effect owns its RNG stream (``seed + 1540``) and plans its own audio stage
because the dry/wet mix needs explicit labels; it is a normal audio effect, not
a pre-pass.
"""

from __future__ import annotations

import random

from video_uniq_engine.effects.audio_draws import draw_gates
from video_uniq_engine.effects.audio_stage import channel_layout, plan_audio_stage
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_models import AudioDraw, ChorusPlan
from video_uniq_engine.schemas.effect.audio_params import AudioChorusParams
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "EFFECT_NAME",
    "chorus_graph",
    "draw_chorus",
    "plan_audio_chorus",
]

EFFECT_NAME = "audio_chorus"
_FALLBACK_SAMPLE_RATE = 48000
_SECOND_TAP_SCALE = 0.65
_SECOND_TAP_DECAY = 0.3
_SECOND_TAP_SPEED_SCALE = 0.85
_SECOND_TAP_DEPTH_SCALE = 0.6


def draw_chorus(
    params: AudioChorusParams,
    rng: random.Random,
) -> tuple[AudioDraw, ChorusPlan | None]:
    """Resolve both application gates, then the natural chorus values.

    ``probability`` and ``channel_skip`` are gates only: the first compares the
    roll with ``roll >= probability``, the second skips when the skip roll falls
    below the threshold. Neither scales the chorus amount.
    """
    if not params.audio_chorus_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default"), None
    probability, roll, skip_threshold, skip_roll, resolved = draw_gates(
        rng,
        probability_min=params.audio_chorus_probability_min,
        probability_max=params.audio_chorus_probability_max,
        channel_skip_min=params.audio_chorus_channel_skip_min,
        channel_skip_max=params.audio_chorus_channel_skip_max,
    )
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip"), None
    if skip_roll < skip_threshold:
        return AudioDraw(resolved=resolved, reason="channel_skip"), None
    plan = _draw_plan(params, rng)
    resolved.update(
        depth=plan.depth,
        rate=plan.rate,
        delay_ms=plan.delay_ms,
        mix=plan.mix,
        audio="modify",
    )
    return AudioDraw(resolved=resolved, applied=True), plan


def _draw_plan(params: AudioChorusParams, rng: random.Random) -> ChorusPlan:
    """Draw the natural depth, rate, delay and wet mix values."""
    depth = round(
        rng.uniform(params.audio_chorus_depth_min, params.audio_chorus_depth_max),
        6,
    )
    rate = round(
        rng.uniform(params.audio_chorus_rate_min, params.audio_chorus_rate_max),
        6,
    )
    delay_ms = round(
        rng.uniform(
            params.audio_chorus_delay_ms_min,
            params.audio_chorus_delay_ms_max,
        ),
        6,
    )
    mix = round(
        rng.uniform(params.audio_chorus_mix_min, params.audio_chorus_mix_max),
        6,
    )
    return ChorusPlan(depth=depth, rate=rate, delay_ms=delay_ms, mix=mix)


def plan_audio_chorus(context: EffectContext, params: AudioChorusParams) -> EffectPlan:
    """Build the audio-only dry/wet stage, or an explicit skip for no audio."""
    data = params.model_dump(mode="json")
    if not context.has_audio or not context.source.has_audio:
        return plan_audio_stage(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="no_audio"),
            graph=None,
        )
    draw, chorus = draw_chorus(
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
    if chorus is not None:
        graph = chorus_graph(
            chorus,
            duration=context.input_duration,
            sample_rate=context.source.audio_sample_rate or _FALLBACK_SAMPLE_RATE,
            layout=channel_layout(
                context.source.audio_channel_layout,
                context.source.audio_channels,
            ),
        )
    return plan_audio_stage(context, entry, graph=graph)


def chorus_graph(
    plan: ChorusPlan,
    *,
    duration: float,
    sample_rate: int,
    layout: str,
) -> str:
    """Return the labeled dry/wet chorus chain preserving rate, layout and length."""
    second_delay = plan.delay_ms * _SECOND_TAP_SCALE
    second_rate = plan.rate * _SECOND_TAP_SPEED_SCALE
    second_depth = plan.depth * _SECOND_TAP_DEPTH_SCALE
    return (
        f"[vin]null[vout];"
        f"[ain]aformat=sample_rates={sample_rate}:channel_layouts={layout},"
        "asplit=2[achdry][achwet];"
        f"[achwet]chorus=in_gain=1.0:out_gain=1.0:"
        f"delays={second_delay:.6f}|{plan.delay_ms:.6f}:"
        f"decays={_SECOND_TAP_DECAY:.6f}|0.450000:"
        f"speeds={second_rate:.6f}|{plan.rate:.6f}:"
        f"depths={second_depth:.6f}|{plan.depth:.6f}[achmod];"
        f"[achmod]volume={plan.mix:.6f}[achmix];"
        "[achdry]volume=1.0[achorig];"
        "[achorig][achmix]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        "alimiter=limit=0.8:level=0:latency=1,"
        f"apad,atrim=duration={duration:.6f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates={sample_rate}:channel_layouts={layout}[aout]"
    )
