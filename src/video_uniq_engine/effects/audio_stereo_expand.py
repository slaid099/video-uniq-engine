"""Clean ``audio_stereo_expand``: a deterministic mid/side stereo widener.

The source track is split into a dry and a wet branch. The wet branch keeps the
mid component ``(L + R) / 2`` at unity and scales the side component
``(L - R) / 2`` by ``1 + width``, so the stereo image gets wider while the
centre stays exactly where it was. Because the two output channels are
``mid + (1 + width) * side`` and ``mid - (1 + width) * side``, their sum is the
source sum for every width: the mono fold-down is bit-identical, so the fold
cannot cancel, invert phase or turn to mush.

The branches are crossfaded at the drawn mix; the dry share keeps the original
audible and dominant, and the tail restores sample rate, layout and duration
exactly. The effect owns its RNG stream (``seed + 1580``) and is a normal audio
effect, not a pre-pass. A zero width is an exact identity: no filter is
emitted. Only two-channel stereo sources are widened; any other layout is
recorded as an explicit no-op skip instead of a failure.
"""

from __future__ import annotations

import random

from video_uniq_engine.effects.audio_draws import draw_gates
from video_uniq_engine.effects.audio_stage import channel_layout, plan_audio_stage
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_models import AudioDraw, StereoExpandPlan
from video_uniq_engine.schemas.effect.audio_params import AudioStereoExpandParams
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "EFFECT_NAME",
    "draw_stereo_expand",
    "plan_audio_stereo_expand",
    "stereo_expand_graph",
]

EFFECT_NAME = "audio_stereo_expand"
_FALLBACK_SAMPLE_RATE = 48000
_LIMITER_LIMIT = 0.95
_STEREO_CHANNELS = 2


def draw_stereo_expand(
    params: AudioStereoExpandParams,
    rng: random.Random,
) -> tuple[AudioDraw, StereoExpandPlan | None]:
    """Resolve both application gates, then the natural width and wet share.

    ``probability`` and ``channel_skip`` are gates only: the first skips when
    ``roll >= probability``, the second when the skip roll falls below the
    threshold. Neither scales the widening amount.
    """
    if not params.audio_stereo_expand_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default"), None
    probability, roll, skip_threshold, skip_roll, resolved = draw_gates(
        rng,
        probability_min=params.audio_stereo_expand_probability_min,
        probability_max=params.audio_stereo_expand_probability_max,
        channel_skip_min=params.audio_stereo_expand_channel_skip_min,
        channel_skip_max=params.audio_stereo_expand_channel_skip_max,
    )
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip"), None
    if skip_roll < skip_threshold:
        return AudioDraw(resolved=resolved, reason="channel_skip"), None
    plan = _draw_plan(params, rng)
    resolved.update(width=plan.width, mix=plan.mix, audio="modify")
    return AudioDraw(resolved=resolved, applied=True), plan


def _draw_plan(
    params: AudioStereoExpandParams,
    rng: random.Random,
) -> StereoExpandPlan:
    """Draw the natural extra side gain and wet share values."""
    width = round(
        rng.uniform(
            params.audio_stereo_expand_width_min,
            params.audio_stereo_expand_width_max,
        ),
        6,
    )
    mix = round(
        rng.uniform(
            params.audio_stereo_expand_mix_min,
            params.audio_stereo_expand_mix_max,
        ),
        6,
    )
    return StereoExpandPlan(width=width, mix=mix)


def plan_audio_stereo_expand(
    context: EffectContext,
    params: AudioStereoExpandParams,
) -> EffectPlan:
    """Build the audio-only widener stage, or an explicit skip for no audio."""
    data = params.model_dump(mode="json")
    if not context.has_audio or not context.source.has_audio:
        return plan_audio_stage(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="no_audio"),
            graph=None,
        )
    if not _is_stereo(context):
        return plan_audio_stage(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="mono_source"),
            graph=None,
        )
    draw, expand = draw_stereo_expand(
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
    if expand is not None and expand.width != 0.0:
        graph = stereo_expand_graph(
            expand,
            duration=context.input_duration,
            sample_rate=context.source.audio_sample_rate or _FALLBACK_SAMPLE_RATE,
            layout=channel_layout(
                context.source.audio_channel_layout,
                context.source.audio_channels,
            ),
        )
    return plan_audio_stage(context, entry, graph=graph)


def _is_stereo(context: EffectContext) -> bool:
    """Return whether the source carries exactly two channels to widen."""
    layout = context.source.audio_channel_layout
    if layout == "mono":
        return False
    channels = context.source.audio_channels
    return channels is None or channels == _STEREO_CHANNELS


def stereo_expand_graph(
    plan: StereoExpandPlan,
    *,
    duration: float,
    sample_rate: int,
    layout: str,
) -> str:
    """Return the labeled dry/wet widener preserving rate, layout and length.

    The wet coefficients are the mid/side expansion written directly as a two
    channel ``pan``: ``(1 + width / 2) * L - (width / 2) * R`` on the left and
    the mirrored pair on the right. Both output channels therefore sum back to
    ``L + R`` exactly, so no width can invert or cancel the mono fold-down.
    """
    direct = 1.0 + plan.width / 2.0
    cross = plan.width / 2.0
    dry_gain = 1.0 - plan.mix
    return (
        f"[vin]null[vout];"
        f"[ain]aformat=sample_rates={sample_rate}:channel_layouts={layout},"
        "asplit=2[aexpwet][aexpdry];"
        f"[aexpwet]pan=stereo|"
        f"c0={direct:.6f}*c0-{cross:.6f}*c1|"
        f"c1={direct:.6f}*c1-{cross:.6f}*c0,"
        f"volume={plan.mix:.6f}[aexpmix];"
        f"[aexpdry]volume={dry_gain:.6f}[aexporig];"
        "[aexporig][aexpmix]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit={_LIMITER_LIMIT:.6f}:level=0:latency=1,"
        f"apad,atrim=duration={duration:.6f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_rates={sample_rate}:channel_layouts={layout}[aout]"
    )
