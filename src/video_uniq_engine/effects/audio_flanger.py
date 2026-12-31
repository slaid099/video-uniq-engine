"""Clean ``audio_flanger``: a deterministic short modulated delay under the original.

The effect splits the source track, sends one branch through the stock FFmpeg
``flanger`` filter and mixes the wet copy below the untouched dry track at the
drawn ``0.1..0.5`` weight. Depth, rate, delay and feedback follow the natural
flanger window, so the original voice stays audible and dominant, no noise
source, external asset or wholesale replacement is involved, and the source
track is never removed.

The effect owns its RNG stream (``seed + 1550``) and plans its own audio stage
because the dry/wet mix needs explicit labels; it is a normal audio effect, not
a pre-pass.
"""

from __future__ import annotations

import random

from video_uniq_engine.effects.audio_draws import draw_gates
from video_uniq_engine.effects.audio_stage import channel_layout, plan_audio_stage
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_models import AudioDraw, FlangerPlan
from video_uniq_engine.schemas.effect.audio_params import AudioFlangerParams
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "EFFECT_NAME",
    "draw_flanger",
    "flanger_graph",
    "plan_audio_flanger",
]

EFFECT_NAME = "audio_flanger"
_FALLBACK_SAMPLE_RATE = 48000
_SWEEP_MS_PER_DEPTH = 10.0
_FEEDBACK_PERCENT = 100.0
_WET_PERCENT = 100.0


def draw_flanger(
    params: AudioFlangerParams,
    rng: random.Random,
) -> tuple[AudioDraw, FlangerPlan | None]:
    """Resolve both application gates, then the natural flanger values.

    ``probability`` and ``channel_skip`` are gates only: the first compares the
    roll with ``roll >= probability``, the second skips when the skip roll falls
    below the threshold. Neither scales the flanger amount.
    """
    if not params.audio_flanger_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default"), None
    probability, roll, skip_threshold, skip_roll, resolved = draw_gates(
        rng,
        probability_min=params.audio_flanger_probability_min,
        probability_max=params.audio_flanger_probability_max,
        channel_skip_min=params.audio_flanger_channel_skip_min,
        channel_skip_max=params.audio_flanger_channel_skip_max,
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
        feedback=plan.feedback,
        mix=plan.mix,
        audio="modify",
    )
    return AudioDraw(resolved=resolved, applied=True), plan


def _draw_plan(params: AudioFlangerParams, rng: random.Random) -> FlangerPlan:
    """Draw the natural depth, rate, base delay, feedback and wet mix values."""
    depth = round(
        rng.uniform(params.audio_flanger_depth_min, params.audio_flanger_depth_max),
        6,
    )
    rate = round(
        rng.uniform(params.audio_flanger_rate_min, params.audio_flanger_rate_max),
        6,
    )
    delay_ms = round(
        rng.uniform(
            params.audio_flanger_delay_ms_min,
            params.audio_flanger_delay_ms_max,
        ),
        6,
    )
    feedback = round(
        rng.uniform(
            params.audio_flanger_feedback_min,
            params.audio_flanger_feedback_max,
        ),
        6,
    )
    mix = round(
        rng.uniform(params.audio_flanger_mix_min, params.audio_flanger_mix_max),
        6,
    )
    return FlangerPlan(
        depth=depth,
        rate=rate,
        delay_ms=delay_ms,
        feedback=feedback,
        mix=mix,
    )


def plan_audio_flanger(context: EffectContext, params: AudioFlangerParams) -> EffectPlan:
    """Build the audio-only dry/wet stage, or an explicit skip for no audio."""
    data = params.model_dump(mode="json")
    if not context.has_audio or not context.source.has_audio:
        return plan_audio_stage(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="no_audio"),
            graph=None,
        )
    draw, flanger = draw_flanger(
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
    if flanger is not None:
        graph = flanger_graph(
            flanger,
            duration=context.input_duration,
            sample_rate=context.source.audio_sample_rate or _FALLBACK_SAMPLE_RATE,
            layout=channel_layout(
                context.source.audio_channel_layout,
                context.source.audio_channels,
            ),
        )
    return plan_audio_stage(context, entry, graph=graph)


def flanger_graph(
    plan: FlangerPlan,
    *,
    duration: float,
    sample_rate: int,
    layout: str,
) -> str:
    """Return the labeled dry/wet flanger chain preserving rate, layout and length."""
    sweep_ms = plan.depth * _SWEEP_MS_PER_DEPTH
    return (
        f"[vin]null[vout];"
        f"[ain]aformat=sample_rates={sample_rate}:channel_layouts={layout},"
        "asplit=2[afl_dry][afl_wet];"
        f"[afl_wet]flanger=delay={plan.delay_ms:.6f}:"
        f"depth={sweep_ms:.6f}:"
        f"regen={plan.feedback * _FEEDBACK_PERCENT:.6f}:"
        f"width={_WET_PERCENT:.6f}:"
        f"speed={plan.rate:.6f}:shape=sinusoidal:phase=25.0:interp=linear"
        "[afl_mod];"
        f"[afl_mod]volume={plan.mix:.6f}[afl_mix];"
        "[afl_dry]volume=1.0[afl_orig];"
        "[afl_orig][afl_mix]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        "volume=0.85,"
        "alimiter=limit=0.5:attack=0.1:release=50:level=0:latency=1,"
        f"apad,atrim=duration={duration:.6f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates={sample_rate}:channel_layouts={layout}[aout]"
    )
