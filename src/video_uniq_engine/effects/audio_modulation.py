"""Clean ``audio_modulation``: seeded vibrato, tremolo, echo, reverb, compression.

The effect changes the sound time structure with the natural effects of the
360 Uniquizer audio set, built from stock FFmpeg filters: vibrato and tremolo
modulate pitch and level, three short echo taps add a chorus/flanger smear, a
longer tap group adds the seeded echo decay and room reflection, and the
compressor with the lookahead limiter keeps the speech forward without clipping.
No noise source, external asset or wholesale replacement is involved, and the
source track is never removed.

The effect owns its RNG stream (``seed + 1530``) and plans its own audio stage
because the chain has several echo branches; it is a normal audio effect, not a
pre-pass.
"""

from __future__ import annotations

import random

from video_uniq_engine.effects.audio_draws import draw_gates
from video_uniq_engine.effects.audio_stage import plan_audio_stage
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_models import AudioDraw, ModulationPlan
from video_uniq_engine.schemas.effect.audio_params import AudioModulationParams
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "EFFECT_NAME",
    "draw_modulation",
    "modulation_graph",
    "plan_audio_modulation",
]

EFFECT_NAME = "audio_modulation"
_FALLBACK_SAMPLE_RATE = 48000
_FLANGER_DELAYS_MS = (25.0, 45.0, 70.0)
_ECHO_DELAYS_MS = (70.0, 140.0, 220.0)
_REVERB_DELAYS_MS = (40.0, 80.0, 120.0, 160.0)
_TREMOLO_SCALE = 0.5
_TREMOLO_RATE_SCALE = 1.25


def draw_modulation(
    params: AudioModulationParams,
    rng: random.Random,
) -> tuple[AudioDraw, ModulationPlan | None]:
    """Resolve the two application gates, then every natural modulation value.

    ``probability`` and ``channel_skip`` are gates only: the first compares the
    roll with ``roll >= probability``, the second skips when the skip roll falls
    below the threshold. Neither scales the modulation amount.
    """
    if not params.audio_modulation_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default"), None
    probability, roll, skip_threshold, skip_roll, resolved = draw_gates(
        rng,
        probability_min=params.audio_modulation_probability_min,
        probability_max=params.audio_modulation_probability_max,
        channel_skip_min=params.audio_modulation_channel_skip_min,
        channel_skip_max=params.audio_modulation_channel_skip_max,
    )
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip"), None
    if skip_roll < skip_threshold:
        return AudioDraw(resolved=resolved, reason="channel_skip"), None
    plan = _draw_plan(params, rng)
    resolved.update(
        depth=plan.depth,
        rate=plan.rate,
        echo_decay=plan.echo_decay,
        reverb_room=plan.reverb_room,
        compression_ratio=plan.compression_ratio,
        tremolo_depth=plan.tremolo_depth,
        tremolo_rate=plan.tremolo_rate,
        audio="modify",
    )
    return AudioDraw(resolved=resolved, applied=True), plan


def _draw_plan(params: AudioModulationParams, rng: random.Random) -> ModulationPlan:
    """Draw the natural depth, rate, decay, room and compression values."""
    depth = round(
        rng.uniform(params.audio_modulation_depth_min, params.audio_modulation_depth_max),
        6,
    )
    rate = round(
        rng.uniform(params.audio_modulation_rate_min, params.audio_modulation_rate_max),
        6,
    )
    echo_decay = round(
        rng.uniform(
            params.audio_modulation_echo_decay_min,
            params.audio_modulation_echo_decay_max,
        ),
        6,
    )
    reverb_room = round(
        rng.uniform(
            params.audio_modulation_reverb_room_min,
            params.audio_modulation_reverb_room_max,
        ),
        6,
    )
    compression_ratio = round(
        rng.uniform(
            params.audio_modulation_compression_ratio_min,
            params.audio_modulation_compression_ratio_max,
        ),
        6,
    )
    return ModulationPlan(
        depth=depth,
        rate=rate,
        echo_decay=echo_decay,
        reverb_room=reverb_room,
        compression_ratio=compression_ratio,
        tremolo_depth=round(depth * _TREMOLO_SCALE, 6),
        tremolo_rate=round(_tremolo_rate(rate), 6),
    )


def plan_audio_modulation(
    context: EffectContext,
    params: AudioModulationParams,
) -> EffectPlan:
    """Build the audio-only stage, or an explicit skip for a silent source."""
    data = params.model_dump(mode="json")
    if not context.has_audio or not context.source.has_audio:
        return plan_audio_stage(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="no_audio"),
            graph=None,
        )
    draw, modulation = draw_modulation(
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
    if modulation is not None:
        graph = modulation_graph(
            modulation,
            duration=context.input_duration,
            sample_rate=context.source.audio_sample_rate or _FALLBACK_SAMPLE_RATE,
        )
    return plan_audio_stage(context, entry, graph=graph)


def modulation_graph(
    plan: ModulationPlan,
    *,
    duration: float,
    sample_rate: int,
) -> str:
    """Return the labeled audio chain that preserves rate, layout and length."""
    filters = [
        f"vibrato=f={plan.rate:.6f}:d={plan.depth:.6f}",
        f"tremolo=f={plan.tremolo_rate:.6f}:d={plan.tremolo_depth:.6f}",
        "aecho=in_gain=1.0:out_gain=1.0:"
        f"delays={_delays(_FLANGER_DELAYS_MS)}:decays={_decays(plan.depth, (0.35, 0.22, 0.12))}",
    ]
    if plan.echo_decay > 0.0:
        filters.append(
            "aecho=in_gain=1.0:out_gain=0.95:"
            f"delays={_delays(_ECHO_DELAYS_MS)}:decays={_decays(plan.echo_decay, (1.0, 0.6, 0.3))}"
        )
    if plan.reverb_room > 0.0:
        filters.append(
            "aecho=in_gain=1.0:out_gain=0.9:"
            f"delays={_delays(_REVERB_DELAYS_MS)}:"
            f"decays={_decays(plan.reverb_room, (0.5, 0.35, 0.25, 0.15))}"
        )
    filters.extend(
        (
            f"acompressor=threshold=-18dB:ratio={plan.compression_ratio:.6f}:"
            "attack=5:release=150:makeup=1",
            "alimiter=limit=0.95:level=0",
            f"aresample={sample_rate},apad,atrim=duration={duration:.6f}",
            "asetpts=PTS-STARTPTS[aout]",
        )
    )
    return "[vin]null[vout];[ain]" + ",".join(filters)


def _tremolo_rate(rate: float) -> float:
    """Keep the faster tremolo beat inside the natural 0.5..8.0 Hz window."""
    return min(max(rate * _TREMOLO_RATE_SCALE, 0.5), 8.0)


def _delays(values: tuple[float, ...]) -> str:
    """Format millisecond delays for the ``aecho`` argument."""
    return "|".join(f"{value:.6f}" for value in values)


def _decays(base: float, factors: tuple[float, ...]) -> str:
    """Scale one resolved decay or room share into the tap decay list."""
    return "|".join(f"{base * factor:.6f}" for factor in factors)
