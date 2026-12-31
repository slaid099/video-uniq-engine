"""Clean ``audio_compression``: deterministic dynamics compression of the source.

The effect compresses the original track with the stock FFmpeg ``acompressor``
filter: the drawn threshold, ratio, attack and release flatten the dynamics and
the makeup gain restores the level, while the lookahead limiter keeps the speech
forward without clipping. The source track is never removed or replaced, no
noise source or external asset is involved, and the sample rate, layout and
duration are preserved.

The effect owns its RNG stream (``seed + 1560``) and is a normal audio effect,
not a pre-pass.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from video_uniq_engine.effects.audio_draws import draw_gates
from video_uniq_engine.effects.audio_stage import channel_layout, plan_audio_stage
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_models import AudioDraw
from video_uniq_engine.schemas.effect.audio_params import AudioCompressionParams
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "EFFECT_NAME",
    "CompressionPlan",
    "compression_graph",
    "draw_compression",
    "plan_audio_compression",
]

EFFECT_NAME = "audio_compression"
_FALLBACK_SAMPLE_RATE = 48000
_KNEE_DB = 2.88
_LIMITER_LIMIT = 0.95


@dataclass(frozen=True)
class CompressionPlan:
    """Resolved threshold, ratio, attack, release and makeup of one stage."""

    threshold_db: float
    ratio: float
    attack_ms: float
    release_ms: float
    makeup_db: float


def draw_compression(
    params: AudioCompressionParams,
    rng: random.Random,
) -> tuple[AudioDraw, CompressionPlan | None]:
    """Resolve both application gates, then the natural compressor values.

    ``probability`` and ``channel_skip`` are gates only: the first compares the
    roll with ``roll >= probability``, the second skips when the skip roll falls
    below the threshold. Neither scales the compression amount.
    """
    if not params.audio_compression_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default"), None
    probability, roll, skip_threshold, skip_roll, resolved = draw_gates(
        rng,
        probability_min=params.audio_compression_probability_min,
        probability_max=params.audio_compression_probability_max,
        channel_skip_min=params.audio_compression_channel_skip_min,
        channel_skip_max=params.audio_compression_channel_skip_max,
    )
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip"), None
    if skip_roll < skip_threshold:
        return AudioDraw(resolved=resolved, reason="channel_skip"), None
    plan = _draw_plan(params, rng)
    resolved.update(
        threshold_db=plan.threshold_db,
        ratio=plan.ratio,
        attack_ms=plan.attack_ms,
        release_ms=plan.release_ms,
        makeup_db=plan.makeup_db,
        audio="modify",
    )
    return AudioDraw(resolved=resolved, applied=True), plan


def _draw_plan(params: AudioCompressionParams, rng: random.Random) -> CompressionPlan:
    """Draw the natural threshold, ratio, attack, release and makeup values."""
    threshold_db = round(
        rng.uniform(
            params.audio_compression_threshold_db_min,
            params.audio_compression_threshold_db_max,
        ),
        6,
    )
    ratio = round(
        rng.uniform(
            params.audio_compression_ratio_min,
            params.audio_compression_ratio_max,
        ),
        6,
    )
    attack_ms = round(
        rng.uniform(
            params.audio_compression_attack_ms_min,
            params.audio_compression_attack_ms_max,
        ),
        6,
    )
    release_ms = round(
        rng.uniform(
            params.audio_compression_release_ms_min,
            params.audio_compression_release_ms_max,
        ),
        6,
    )
    makeup_db = round(
        rng.uniform(
            params.audio_compression_makeup_db_min,
            params.audio_compression_makeup_db_max,
        ),
        6,
    )
    return CompressionPlan(
        threshold_db=threshold_db,
        ratio=ratio,
        attack_ms=attack_ms,
        release_ms=release_ms,
        makeup_db=makeup_db,
    )


def plan_audio_compression(
    context: EffectContext,
    params: AudioCompressionParams,
) -> EffectPlan:
    """Build the audio-only stage, or an explicit skip for a silent source."""
    data = params.model_dump(mode="json")
    if not context.has_audio or not context.source.has_audio:
        return plan_audio_stage(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="no_audio"),
            graph=None,
        )
    draw, compression = draw_compression(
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
    if compression is not None:
        graph = compression_graph(
            compression,
            duration=context.input_duration,
            sample_rate=context.source.audio_sample_rate or _FALLBACK_SAMPLE_RATE,
            layout=channel_layout(
                context.source.audio_channel_layout,
                context.source.audio_channels,
            ),
        )
    return plan_audio_stage(context, entry, graph=graph)


def compression_graph(
    plan: CompressionPlan,
    *,
    duration: float,
    sample_rate: int,
    layout: str,
) -> str:
    """Return the labeled compressor chain preserving rate, layout and length."""
    makeup = 10 ** (plan.makeup_db / 20.0)
    return (
        f"[vin]null[vout];"
        f"[ain]aformat=sample_rates={sample_rate}:channel_layouts={layout},"
        f"acompressor=threshold={plan.threshold_db:.6f}dB:"
        f"ratio={plan.ratio:.6f}:"
        f"attack={plan.attack_ms:.6f}:"
        f"release={plan.release_ms:.6f}:"
        f"makeup={makeup:.6f}:"
        f"knee={_KNEE_DB:.6f},"
        f"alimiter=limit={_LIMITER_LIMIT:.6f}:level=0,"
        f"apad,atrim=duration={duration:.6f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates={sample_rate}:channel_layouts={layout}[aout]"
    )
