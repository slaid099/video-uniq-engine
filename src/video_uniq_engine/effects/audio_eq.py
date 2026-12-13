"""Probability-gated EQ, echo and reverb draws for the audio chain."""

from __future__ import annotations

import random

from video_uniq_engine.effects.audio_draws import AudioDraw, _probability
from video_uniq_engine.schemas.effect.audio_params import (
    AudioBassParams,
    AudioEchoParams,
    AudioMidrangeParams,
    AudioReverbParams,
    AudioTrebleParams,
)

__all__ = [
    "draw_bass",
    "draw_echo_reverb",
    "draw_midrange",
    "draw_treble",
]


def draw_bass(params: AudioBassParams, rng: random.Random) -> AudioDraw:
    """Draw the donor low-shelf probability and gain."""
    return _draw_eq(
        enabled=params.audio_bass_enabled,
        probability_min=params.audio_bass_probability_min,
        probability_max=params.audio_bass_probability_max,
        value_min=params.audio_bass_min,
        value_max=params.audio_bass_max,
        rng=rng,
        filter_name="bass",
        extra=f"frequency={params.audio_bass_frequency:.6f}",
    )


def draw_midrange(params: AudioMidrangeParams, rng: random.Random) -> AudioDraw:
    """Draw the donor midrange equalizer probability and gain."""
    return _draw_eq(
        enabled=params.audio_midrange_enabled,
        probability_min=params.audio_midrange_probability_min,
        probability_max=params.audio_midrange_probability_max,
        value_min=params.audio_midrange_min,
        value_max=params.audio_midrange_max,
        rng=rng,
        filter_name="equalizer",
        extra=(
            f"frequency={params.audio_midrange_frequency:.6f}:"
            f"width_type=q:width={params.audio_midrange_q:.6f}"
        ),
    )


def draw_treble(params: AudioTrebleParams, rng: random.Random) -> AudioDraw:
    """Draw the donor high-shelf probability and gain."""
    return _draw_eq(
        enabled=params.audio_treble_enabled,
        probability_min=params.audio_treble_probability_min,
        probability_max=params.audio_treble_probability_max,
        value_min=params.audio_treble_min,
        value_max=params.audio_treble_max,
        rng=rng,
        filter_name="treble",
        extra=f"frequency={params.audio_treble_frequency:.6f}",
    )


def draw_echo_reverb(
    echo: AudioEchoParams | None,
    reverb: AudioReverbParams | None,
    rng: random.Random,
) -> tuple[AudioDraw | None, AudioDraw | None]:
    """Draw the donor echo/reverb mutex without consuming reverb on echo."""
    echo_draw = _draw_echo(echo, rng) if echo is not None else None
    if echo_draw is not None and echo_draw.applied:
        mutex = (
            AudioDraw(resolved={"mutex": "echo"}, reason="mutex_echo")
            if reverb is not None
            else None
        )
        return echo_draw, mutex
    reverb_draw = _draw_reverb(reverb, rng) if reverb is not None else None
    return echo_draw, reverb_draw


def _draw_eq(
    *,
    enabled: bool,
    probability_min: float,
    probability_max: float,
    value_min: float,
    value_max: float,
    rng: random.Random,
    filter_name: str,
    extra: str,
) -> AudioDraw:
    """Draw one probability-gated equalizer band in donor order."""
    if not enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    probability, roll = _probability(rng, probability_min, probability_max)
    resolved = {"probability": round(probability, 6), "roll": round(roll, 6)}
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip")
    gain = rng.uniform(value_min, value_max)
    resolved["gain"] = round(gain, 6)
    return AudioDraw(
        filter=f"{filter_name}=g={gain:.6f}:{extra}",
        resolved=resolved,
        applied=True,
    )


def _draw_echo(params: AudioEchoParams, rng: random.Random) -> AudioDraw:
    """Draw one echo branch with the fixed donor in/out gains."""
    if not params.audio_echo_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    probability, roll = _probability(
        rng,
        params.audio_echo_probability_min,
        params.audio_echo_probability_max,
    )
    resolved = {"probability": round(probability, 6), "roll": round(roll, 6)}
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip")
    delay = rng.randint(params.audio_echo_delay_min, params.audio_echo_delay_max)
    decay = rng.uniform(params.audio_echo_decay_min, params.audio_echo_decay_max)
    resolved.update(delay_ms=delay, decay=round(decay, 6))
    return AudioDraw(
        filter=(
            f"aecho=in_gain={params.audio_echo_in_gain:.6f}:"
            f"out_gain={params.audio_echo_out_gain:.6f}:"
            f"delays={delay}:decays={decay:.6f}"
        ),
        resolved=resolved,
        applied=True,
    )


def _draw_reverb(params: AudioReverbParams, rng: random.Random) -> AudioDraw:
    """Draw one reverb branch with the fixed donor in/out gains."""
    if not params.audio_reverb_enabled:
        return AudioDraw(resolved={"enabled": False}, reason="disabled_by_default")
    probability, roll = _probability(
        rng,
        params.audio_reverb_probability_min,
        params.audio_reverb_probability_max,
    )
    resolved = {"probability": round(probability, 6), "roll": round(roll, 6)}
    if roll >= probability:
        return AudioDraw(resolved=resolved, reason="probability_skip")
    delay = rng.randint(params.audio_reverb_delay_min, params.audio_reverb_delay_max)
    decay = rng.uniform(params.audio_reverb_decay_min, params.audio_reverb_decay_max)
    resolved.update(delay_ms=delay, decay=round(decay, 6))
    return AudioDraw(
        filter=(
            f"aecho=in_gain={params.audio_reverb_in_gain:.6f}:"
            f"out_gain={params.audio_reverb_out_gain:.6f}:"
            f"delays={delay}:decays={decay:.6f}"
        ),
        resolved=resolved,
        applied=True,
    )
