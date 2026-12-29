"""Clean ``audio_time_warp``: deterministic short-window reordering.

The effect splits the source audio into contiguous short windows and swaps
adjacent pairs in a seeded order. Every window keeps its original samples, the
windows are joined back with short fades instead of overlapping crossfades, and
the final tail normalizes duration, sample rate and layout. Speech therefore
keeps its content and intelligibility while the time structure changes; no
noise, external asset or wholesale replacement is involved.

The graph owns several labeled branches, so the effect plans its own audio
stage instead of joining the merged comma-chain of the main audio group.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_models import AudioDraw
from video_uniq_engine.schemas.effect.audio_params import AudioTimeWarpParams
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "EFFECT_NAME",
    "TimeWarpPlan",
    "draw_time_warp",
    "plan_audio_time_warp",
    "time_warp_graph",
]

EFFECT_NAME = "audio_time_warp"

_WEAK_WINDOW = 0.5
_STRONG_WINDOW = 0.2
_MIN_FADE = 0.004
_MAX_FADE = 0.008
_MAX_SEGMENTS = 48


@dataclass(frozen=True)
class TimeWarpPlan:
    """Resolved window grid and output order of one time-warp stage."""

    strength: float
    window: float
    fade: float
    segments: tuple[tuple[float, float], ...]
    swaps: int


def draw_time_warp(
    params: AudioTimeWarpParams,
    rng: random.Random,
    *,
    duration: float,
) -> tuple[AudioDraw, TimeWarpPlan | None]:
    """Resolve the probability gate, strength and seeded window order."""
    if not params.audio_time_warp_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default"), None
    probability = rng.uniform(
        params.audio_time_warp_probability_min,
        params.audio_time_warp_probability_max,
    )
    roll = rng.random()
    resolved: dict[str, float | int] = {
        "probability": round(probability, 6),
        "roll": round(roll, 6),
    }
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip"), None
    strength = round(
        rng.uniform(
            params.audio_time_warp_strength_min,
            params.audio_time_warp_strength_max,
        ),
        6,
    )
    resolved["strength"] = strength
    if strength <= 0.0:
        return AudioDraw(resolved=resolved, applied=True), None
    window = _WEAK_WINDOW + (_STRONG_WINDOW - _WEAK_WINDOW) * strength
    if duration > 0.0:
        window = max(min(window, duration / 2.1), duration / _MAX_SEGMENTS)
    bounds = _bounds(duration, window)
    if len(bounds) < 2:
        return AudioDraw(resolved=resolved, applied=True), None
    order, swaps = _order(bounds, rng, 0.35 + 0.5 * strength)
    fade = min(rng.uniform(_MIN_FADE, _MAX_FADE), window / 4.0)
    plan = TimeWarpPlan(
        strength=strength,
        window=round(window, 6),
        fade=round(fade, 6),
        segments=tuple(bounds[index] for index in order),
        swaps=swaps,
    )
    resolved.update(window=round(window, 6), fade=round(fade, 6), segments=len(bounds), swaps=swaps)
    return AudioDraw(resolved=resolved, applied=True), plan


def plan_audio_time_warp(context: EffectContext, params: AudioTimeWarpParams) -> EffectPlan:
    """Build the audio-only stage, or an explicit skip for a silent source."""
    data = params.model_dump(mode="json")
    if not context.has_audio or not context.source.has_audio:
        return _plan(
            context,
            AppliedEffect(name=EFFECT_NAME, params=data, applied=False, reason="no_audio"),
            graph=None,
        )
    draw, warp = draw_time_warp(
        params,
        effect_rng(context.seed, EFFECT_NAME),
        duration=context.input_duration,
    )
    entry = AppliedEffect(
        name=EFFECT_NAME,
        params={**data, **draw.resolved},
        applied=draw.applied,
        reason=draw.reason,
    )
    graph = None
    if warp is not None:
        sample_rate = context.source.audio_sample_rate or 48000
        graph = (
            f"[vin]null[vout];{time_warp_graph(warp)};"
            f"[atw]aresample={sample_rate},apad,atrim=duration="
            f"{context.input_duration:.6f},asetpts=PTS-STARTPTS[aout]"
        )
    return _plan(context, entry, graph=graph)


def time_warp_graph(plan: TimeWarpPlan) -> str:
    """Return the labeled ``atw`` subgraph of the reordered windows."""
    count = len(plan.segments)
    heads = "".join(f"[tw{index}]" for index in range(count))
    parts = [f"[ain]asplit={count}{heads}"]
    for index, (start, end) in enumerate(plan.segments):
        length = end - start
        fade = min(plan.fade, length / 4.0)
        fade_filters = ""
        if fade > 0.0:
            fade_filters = (
                f",afade=t=in:st=0:d={fade:.6f},afade=t=out:st={length - fade:.6f}:d={fade:.6f}"
            )
        parts.append(
            f"[tw{index}]atrim=start={start:.6f}:end={end:.6f},"
            f"asetpts=PTS-STARTPTS{fade_filters}[tws{index}]"
        )
    inputs = "".join(f"[tws{index}]" for index in range(count))
    parts.append(f"{inputs}concat=n={count}:v=0:a=1[atw]")
    return ";".join(parts)


def _plan(context: EffectContext, entry: AppliedEffect, *, graph: str | None) -> EffectPlan:
    """Declare an audio stream only when the source has one to preserve.

    A source without audio must keep the empty QC profile, exactly like
    ``audio.py::_no_audio_plan``: an ``expected_audio_streams=1`` declaration
    would make the merged QC fail a render the effect cannot produce audio for.
    """
    qc_profile = QcProfile()
    if context.has_audio:
        qc_profile = QcProfile(expected_audio_streams=1)
    if graph is not None:
        layout, channels = _layout(context)
        qc_profile = QcProfile(
            expected_audio_streams=1,
            expected_audio_duration=context.input_duration,
            expected_audio_sample_rate=context.source.audio_sample_rate or 48000,
            expected_audio_channels=channels,
            expected_audio_channel_layout=layout,
        )
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=context.input_duration,
        geometry=None,
        qc_profile=qc_profile,
        applied_effects=(entry,),
    )


def _layout(context: EffectContext) -> tuple[str, int | None]:
    """Resolve the expected layout and channel count from the source probe."""
    channels = context.source.audio_channels
    layout = context.source.audio_channel_layout
    if not layout:
        layout = "stereo" if channels is None or channels >= 2 else "mono"
    if layout == "mono":
        return layout, 1
    if layout == "stereo":
        return layout, 2
    return layout, channels


def _bounds(duration: float, window: float) -> list[tuple[float, float]]:
    """Split ``0..duration`` into contiguous, non-degenerate windows."""
    bounds: list[tuple[float, float]] = []
    start = 0.0
    while start < duration:
        end = min(start + window, duration)
        if end - start > 1e-9:
            bounds.append((start, end))
        start = end
    return bounds


def _order(
    bounds: list[tuple[float, float]],
    rng: random.Random,
    probability: float,
) -> tuple[tuple[int, ...], int]:
    """Swap each adjacent pair with the seeded chance and force one swap."""
    order = list(range(len(bounds)))
    swaps = 0
    for index in range(0, len(order) - 1, 2):
        if rng.random() < probability:
            order[index], order[index + 1] = order[index + 1], order[index]
            swaps += 1
    if swaps == 0 and len(order) >= 2:
        order[0], order[1] = order[1], order[0]
        swaps = 1
    return tuple(order), swaps
