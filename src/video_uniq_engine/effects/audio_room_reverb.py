"""Clean ``audio_room_reverb``: a deterministic short natural room tail.

The source track is split into a dry and a wet branch. The wet branch runs
through FFmpeg's own multi-tap ``aecho`` with a geometric reflection ladder
built from the drawn ``decay``, so the tail is a dense small-room cluster of
early reflections and needs no external impulse, convolution asset or noise
source. The first reflection lands at the drawn ``pre_delay_ms`` and further
taps follow at ``10 + 25 * decay`` ms, while each tap decays as
``0.7 * decay ** (index + 1)``.

The wet branch carries only the reflections: ``aecho`` runs with
``in_gain=0`` so the direct copy is muted and the branch keeps the reflected
tail alone, scaled by the drawn ``mix``. The dry branch stays at unity, so the
original track is preserved exactly and only the tail is added; the original
voice therefore stays audible and dominant. The tail is trimmed back to the
input duration, so the audio (and the video) keep their exact length, and the
tail of the clip is never extended.

The effect owns its RNG stream (``seed + 1590``) and is a normal audio effect,
not a pre-pass.
"""

from __future__ import annotations

import random

from video_uniq_engine.effects.audio_draws import draw_gates
from video_uniq_engine.effects.audio_stage import channel_layout, plan_audio_stage
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_models import AudioDraw, RoomReverbPlan
from video_uniq_engine.schemas.effect.audio_params import AudioRoomReverbParams
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "EFFECT_NAME",
    "draw_room_reverb",
    "plan_audio_room_reverb",
    "room_reverb_graph",
    "tap_decays",
    "tap_delays",
]

EFFECT_NAME = "audio_room_reverb"
_FALLBACK_SAMPLE_RATE = 48000
_TAP_COUNT = 6
_BASE_SPACING_MS = 10.0
_DECAY_SPACING_MS = 25.0
_REFLECTION_SCALE = 0.7
_LIMITER_LIMIT = 0.9


def draw_room_reverb(
    params: AudioRoomReverbParams,
    rng: random.Random,
) -> tuple[AudioDraw, RoomReverbPlan | None]:
    """Resolve both application gates, then the natural room values.

    ``probability`` and ``channel_skip`` are gates only: the first skips when
    ``roll >= probability``, the second when the skip roll falls below the
    threshold. Neither scales the reverb amount.
    """
    if not params.audio_room_reverb_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default"), None
    probability, roll, skip_threshold, skip_roll, resolved = draw_gates(
        rng,
        probability_min=params.audio_room_reverb_probability_min,
        probability_max=params.audio_room_reverb_probability_max,
        channel_skip_min=params.audio_room_reverb_channel_skip_min,
        channel_skip_max=params.audio_room_reverb_channel_skip_max,
    )
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip"), None
    if skip_roll < skip_threshold:
        return AudioDraw(resolved=resolved, reason="channel_skip"), None
    plan = _draw_plan(params, rng)
    resolved.update(decay=plan.decay, pre_delay_ms=plan.pre_delay_ms, mix=plan.mix, audio="modify")
    return AudioDraw(resolved=resolved, applied=True), plan


def _draw_plan(params: AudioRoomReverbParams, rng: random.Random) -> RoomReverbPlan:
    """Draw the natural decay, pre-delay and wet share values."""
    decay = round(
        rng.uniform(
            params.audio_room_reverb_decay_min,
            params.audio_room_reverb_decay_max,
        ),
        6,
    )
    pre_delay_ms = round(
        rng.uniform(
            params.audio_room_reverb_pre_delay_ms_min,
            params.audio_room_reverb_pre_delay_ms_max,
        ),
        6,
    )
    mix = round(
        rng.uniform(
            params.audio_room_reverb_mix_min,
            params.audio_room_reverb_mix_max,
        ),
        6,
    )
    return RoomReverbPlan(decay=decay, pre_delay_ms=pre_delay_ms, mix=mix)


def plan_audio_room_reverb(context: EffectContext, params: AudioRoomReverbParams) -> EffectPlan:
    """Build the audio-only room reverb stage, or an explicit skip for no audio."""
    data = params.model_dump(mode="json")
    if not context.has_audio or not context.source.has_audio:
        return plan_audio_stage(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="no_audio"),
            graph=None,
        )
    draw, room = draw_room_reverb(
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
    if room is not None:
        graph = room_reverb_graph(
            room,
            duration=context.input_duration,
            sample_rate=context.source.audio_sample_rate or _FALLBACK_SAMPLE_RATE,
            layout=channel_layout(
                context.source.audio_channel_layout,
                context.source.audio_channels,
            ),
        )
    return plan_audio_stage(context, entry, graph=graph)


def tap_delays(pre_delay_ms: float, decay: float) -> tuple[float, ...]:
    """Return the early-reflection delays of one natural small-room ladder."""
    step = _BASE_SPACING_MS + _DECAY_SPACING_MS * decay
    return tuple(round(pre_delay_ms + index * step, 6) for index in range(_TAP_COUNT))


def tap_decays(decay: float) -> tuple[float, ...]:
    """Return the geometric reflection gains, so a longer decay rings longer.

    The ``0.7`` scale keeps the whole wet path about 9 dB under the dry track at
    the strongest natural setting, so the room is audible without taking over.
    """
    return tuple(round(_REFLECTION_SCALE * decay ** (index + 1), 6) for index in range(_TAP_COUNT))


def room_reverb_graph(
    plan: RoomReverbPlan,
    *,
    duration: float,
    sample_rate: int,
    layout: str,
) -> str:
    """Return the labeled dry/wet room chain preserving rate, layout and length."""
    delays = "|".join(f"{value:.6f}" for value in tap_delays(plan.pre_delay_ms, plan.decay))
    decays = "|".join(f"{value:.6f}" for value in tap_decays(plan.decay))
    return (
        f"[vin]null[vout];"
        f"[ain]aformat=sample_rates={sample_rate}:channel_layouts={layout},"
        "asplit=2[arrvdry][arrvwet];"
        f"[arrvwet]aecho=in_gain=0.0:out_gain=1.0:delays={delays}:decays={decays},"
        f"volume={plan.mix:.6f}[arrvmix];"
        "[arrvdry]volume=1.000000[arrvorig];"
        "[arrvorig][arrvmix]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit={_LIMITER_LIMIT:.6f}:level=0:latency=1,"
        f"apad,atrim=duration={duration:.6f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates={sample_rate}:channel_layouts={layout}[aout]"
    )
