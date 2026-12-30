"""Clean ``audio_quiet_bed``: a deterministic quiet music pad under the source.

The source track stays in the mix at weight ``1.0`` and the synthesized bed is
added below it at the drawn ``0.10..0.25`` level. The bed is a soft chord built
by ``aevalsrc`` with a slow amplitude modulation, so no noise source, external
asset or replacement track is involved. The effect owns its audio stage: the
video stream passes through untouched and the duration, sample rate and channel
layout are restored at the tail.
"""

from __future__ import annotations

import random
from typing import Any

from video_uniq_engine.effects.audio_stage import channel_layout
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_models import AudioDraw, QuietBedPlan
from video_uniq_engine.schemas.effect.audio_params import AudioQuietBedParams
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "EFFECT_NAME",
    "QuietBedPlan",
    "draw_quiet_bed",
    "plan_audio_quiet_bed",
    "quiet_bed_graph",
]

EFFECT_NAME = "audio_quiet_bed"

_ROOTS = (174.614, 196.000, 220.000, 246.942)
_MINOR_THIRD = 1.189207
_MAJOR_THIRD = 1.259921
_FIFTH = 1.498307
_ROOT_GAIN = 0.25
_THIRD_GAIN = 0.14
_FIFTH_GAIN = 0.10
_MIN_MOD_RATE = 0.08
_MAX_MOD_RATE = 0.18


def _expression(plan: QuietBedPlan) -> str:
    """Return the deterministic ``aevalsrc`` chord expression."""
    return (
        f"({_ROOT_GAIN:.6f}*sin(2*PI*{plan.root:.3f}*t)"
        f"+{_THIRD_GAIN:.6f}*sin(2*PI*{plan.third:.3f}*t)"
        f"+{_FIFTH_GAIN:.6f}*sin(2*PI*{plan.fifth:.3f}*t)"
        f")*(0.72+0.28*sin(2*PI*{plan.mod_rate:.6f}*t+{plan.phase:.6f}))"
    )


def draw_quiet_bed(
    params: AudioQuietBedParams,
    rng: random.Random,
    *,
    duration: float,
    sample_rate: int,
    channel_layout: str,
) -> tuple[AudioDraw, QuietBedPlan | None]:
    """Resolve the probability gate, level and the seeded chord."""
    if not params.audio_quiet_bed_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default"), None
    probability, roll, resolved = _gate(params, rng)
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip"), None
    level = round(
        rng.uniform(
            params.audio_quiet_bed_level_min,
            params.audio_quiet_bed_level_max,
        ),
        6,
    )
    plan = _draw_chord(
        rng,
        level=level,
        duration=duration,
        sample_rate=sample_rate,
        channel_layout=channel_layout,
    )
    resolved.update(
        level=level,
        root=plan.root,
        third=plan.third,
        fifth=plan.fifth,
        mod_rate=plan.mod_rate,
        phase=plan.phase,
    )
    return AudioDraw(resolved=resolved, applied=True), plan


def _gate(
    params: AudioQuietBedParams,
    rng: random.Random,
) -> tuple[float, float, dict[str, Any]]:
    """Draw the probability pair and the application roll."""
    probability = rng.uniform(
        params.audio_quiet_bed_probability_min,
        params.audio_quiet_bed_probability_max,
    )
    roll = rng.random()
    return (
        probability,
        roll,
        {
            "probability": round(probability, 6),
            "roll": round(roll, 6),
        },
    )


def _draw_chord(
    rng: random.Random,
    *,
    level: float,
    duration: float,
    sample_rate: int,
    channel_layout: str,
) -> QuietBedPlan:
    """Draw the seeded chord, modulation and mix plan."""
    root = _ROOTS[rng.randrange(len(_ROOTS))]
    third_ratio = _MAJOR_THIRD if rng.random() < 0.5 else _MINOR_THIRD
    mod_rate = round(rng.uniform(_MIN_MOD_RATE, _MAX_MOD_RATE), 6)
    phase = round(rng.uniform(0.0, 2.0 * 3.141592653589793), 6)
    return QuietBedPlan(
        level=level,
        root=root,
        third=round(root * third_ratio, 3),
        fifth=round(root * _FIFTH, 3),
        mod_rate=mod_rate,
        phase=phase,
        duration=duration,
        sample_rate=sample_rate,
        channel_layout=channel_layout,
    )


def plan_audio_quiet_bed(context: EffectContext, params: AudioQuietBedParams) -> EffectPlan:
    """Build the audio-only mix stage, or an explicit skip for a silent source."""
    data = params.model_dump(mode="json")
    if not context.has_audio or not context.source.has_audio:
        return _plan(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="no_audio"),
            graph=None,
        )
    layout = channel_layout(context.source.audio_channel_layout, context.source.audio_channels)
    channels = context.source.audio_channels
    sample_rate = context.source.audio_sample_rate or 48000
    draw, bed = draw_quiet_bed(
        params,
        effect_rng(context.seed, EFFECT_NAME),
        duration=context.input_duration,
        sample_rate=sample_rate,
        channel_layout=layout,
    )
    entry = AppliedEffect(
        name=EFFECT_NAME,
        params={**data, **draw.resolved},
        applied=draw.applied,
        reason=draw.reason,
    )
    graph = None
    if bed is not None:
        graph = f"[vin]null[vout];{quiet_bed_graph(bed)}"
    qc_profile = QcProfile()
    if context.has_audio:
        qc_profile = QcProfile(expected_audio_streams=1)
    if bed is not None:
        qc_profile = QcProfile(
            expected_audio_streams=1,
            expected_audio_duration=context.input_duration,
            expected_audio_sample_rate=sample_rate,
            expected_audio_channels=channels,
            expected_audio_channel_layout=layout,
        )
    return _plan(context, entry, graph=graph, qc_profile=qc_profile)


def quiet_bed_graph(plan: QuietBedPlan) -> str:
    """Return the labeled mix of the untouched source and the quiet pad."""
    return (
        f"aevalsrc={_expression(plan)}:s={plan.sample_rate}:d={plan.duration:.6f}[aqbbed];"
        f"[aqbbed]volume={plan.level:.6f},aformat=sample_rates={plan.sample_rate}:"
        f"channel_layouts={plan.channel_layout}[aqblayer];"
        "[ain]volume=1.0[aqborig];"
        "[aqborig][aqblayer]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        "alimiter=limit=0.95:level=0:latency=1,"
        f"apad,atrim=duration={plan.duration:.6f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates={plan.sample_rate}:channel_layouts={plan.channel_layout}[aout]"
    )


def _plan(
    context: EffectContext,
    entry: AppliedEffect,
    *,
    graph: str | None,
    qc_profile: QcProfile | None = None,
) -> EffectPlan:
    """Declare an audio stream only when the source has one to preserve."""
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=context.input_duration,
        geometry=None,
        qc_profile=qc_profile or QcProfile(),
        applied_effects=(entry,),
    )
