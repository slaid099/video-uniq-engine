"""Donor-order dispatch of every present effect into resolved draws."""

from __future__ import annotations

import random
from typing import cast

from pydantic import BaseModel

from video_uniq_engine.effects.audio_draws import (
    AudioDraw,
    draw_loudnorm,
    draw_noise,
    draw_phaser,
    draw_pitch,
    draw_rate,
    draw_spectral,
    draw_stereo_swap,
    draw_stereo_widen,
    draw_volume,
)
from video_uniq_engine.effects.audio_eq import (
    draw_bass,
    draw_echo_reverb,
    draw_midrange,
    draw_treble,
)
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.audio_params import (
    AudioBassParams,
    AudioEchoParams,
    AudioMidrangeParams,
    AudioNoiseParams,
    AudioPhaserParams,
    AudioPitchParams,
    AudioRateParams,
    AudioReverbParams,
    AudioSpectralPoisonParams,
    AudioStereoSwapParams,
    AudioStereoWidenParams,
    AudioTrebleParams,
    AudioVolumeParams,
    LoudnormParams,
)
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = ["draw_all", "filters", "plan_audio_stage"]

_FALLBACK_SAMPLE_RATE = 48000


def draw_all(context: EffectContext, by_name: dict[str, BaseModel]) -> dict[str, AudioDraw]:
    """Replay every present effect in the donor draw order."""
    rng = effect_rng(context.seed, "audio")
    sample_rate = context.source.audio_sample_rate or 48000
    channels = context.source.audio_channels
    layout = channel_layout(context.source.audio_channel_layout, channels)
    draws: dict[str, AudioDraw] = {}
    _draw_always_on(by_name, rng, sample_rate, draws)
    _draw_eq(by_name, rng, draws)
    _echo_reverb(by_name, rng, draws)
    _draw_tools(context, by_name, rng, sample_rate, layout, channels, draws)
    _draw_spectral(context, by_name, sample_rate, layout, draws)
    return draws


def _draw_always_on(
    by_name: dict[str, BaseModel],
    rng: random.Random,
    sample_rate: int,
    draws: dict[str, AudioDraw],
) -> None:
    """Draw pitch, rate and volume from the shared stream, in donor order."""
    if "audio_pitch" in by_name:
        draws["audio_pitch"] = draw_pitch(
            cast(AudioPitchParams, by_name["audio_pitch"]), rng, sample_rate=sample_rate
        )
    if "audio_rate" in by_name:
        draws["audio_rate"] = draw_rate(
            cast(AudioRateParams, by_name["audio_rate"]), rng, sample_rate=sample_rate
        )
    if "audio_volume" in by_name:
        draws["audio_volume"] = draw_volume(cast(AudioVolumeParams, by_name["audio_volume"]), rng)


def _draw_eq(
    by_name: dict[str, BaseModel],
    rng: random.Random,
    draws: dict[str, AudioDraw],
) -> None:
    """Draw the three probability-gated EQ bands in donor order."""
    if "audio_bass" in by_name:
        draws["audio_bass"] = draw_bass(cast(AudioBassParams, by_name["audio_bass"]), rng)
    if "audio_midrange" in by_name:
        draws["audio_midrange"] = draw_midrange(
            cast(AudioMidrangeParams, by_name["audio_midrange"]), rng
        )
    if "audio_treble" in by_name:
        draws["audio_treble"] = draw_treble(cast(AudioTrebleParams, by_name["audio_treble"]), rng)


def _draw_tools(
    context: EffectContext,
    by_name: dict[str, BaseModel],
    rng: random.Random,
    sample_rate: int,
    layout: str,
    channels: int | None,
    draws: dict[str, AudioDraw],
) -> None:
    """Draw noise, stereo tools and loudnorm after the echo branch."""
    if "audio_noise" in by_name:
        draws["audio_noise"] = draw_noise(
            cast(AudioNoiseParams, by_name["audio_noise"]),
            rng,
            seed=context.seed,
            sample_rate=sample_rate,
            channel_layout=layout,
            duration=context.input_duration,
        )
    if "audio_stereo_swap" in by_name:
        draws["audio_stereo_swap"] = draw_stereo_swap(
            cast(AudioStereoSwapParams, by_name["audio_stereo_swap"]), rng
        )
    if "audio_phaser" in by_name:
        draws["audio_phaser"] = draw_phaser(cast(AudioPhaserParams, by_name["audio_phaser"]), rng)
    if "audio_stereo_widen" in by_name:
        draws["audio_stereo_widen"] = draw_stereo_widen(
            cast(AudioStereoWidenParams, by_name["audio_stereo_widen"]),
            rng,
            channels=channels,
        )
    if "loudnorm" in by_name:
        draws["loudnorm"] = draw_loudnorm(cast(LoudnormParams, by_name["loudnorm"]), rng)


def _draw_spectral(
    context: EffectContext,
    by_name: dict[str, BaseModel],
    sample_rate: int,
    layout: str,
    draws: dict[str, AudioDraw],
) -> None:
    """Draw spectral poison from its isolated seed namespace."""
    if "audio_spectral_poison" not in by_name:
        return
    spectral = draw_spectral(
        cast(AudioSpectralPoisonParams, by_name["audio_spectral_poison"]),
        seed=context.seed,
        sample_rate=sample_rate,
        channel_layout=layout,
        duration=context.input_duration,
    )
    draws["audio_spectral_poison"] = AudioDraw(
        resolved=spectral.resolved,
        applied=spectral.applied,
        reason=spectral.reason,
        spectral=spectral.plan,
    )


def filters(draws: dict[str, AudioDraw]) -> dict[str, list[str]]:
    """Collect the donor order around the noise mix point."""
    pre = [
        draws[name].filter
        for name in (
            "audio_pitch",
            "audio_rate",
            "audio_volume",
            "audio_bass",
            "audio_midrange",
            "audio_treble",
            "audio_echo",
            "audio_reverb",
        )
        if name in draws and draws[name].filter is not None
    ]
    post = [
        draws[name].filter
        for name in (
            "audio_stereo_swap",
            "audio_phaser",
            "audio_stereo_widen",
            "loudnorm",
        )
        if name in draws and draws[name].filter is not None
    ]
    return {
        "pre_noise": [value for value in pre if value],
        "post_noise": [value for value in post if value],
    }


def channel_layout(layout: str | None, channels: int | None) -> str:
    """Return a usable FFmpeg channel layout for graph fragments."""
    if layout:
        return layout
    return "stereo" if channels is None or channels >= 2 else "mono"


def plan_audio_stage(
    context: EffectContext,
    entry: AppliedEffect,
    *,
    graph: str | None,
) -> EffectPlan:
    """Declare an audio stream only when the source has one to preserve."""
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=context.input_duration,
        geometry=None,
        qc_profile=_qc_profile(context, graph),
        applied_effects=(entry,),
    )


def _qc_profile(context: EffectContext, graph: str | None) -> QcProfile:
    """Describe the expected stream only when the effect will produce audio."""
    if graph is None:
        return QcProfile(expected_audio_streams=1) if context.has_audio else QcProfile()
    layout = channel_layout(
        context.source.audio_channel_layout,
        context.source.audio_channels,
    )
    return QcProfile(
        expected_audio_streams=1,
        expected_audio_duration=context.input_duration,
        expected_audio_sample_rate=(context.source.audio_sample_rate or _FALLBACK_SAMPLE_RATE),
        expected_audio_channels=_channels(layout, context.source.audio_channels),
        expected_audio_channel_layout=layout,
    )


def _channels(layout: str, channels: int | None) -> int | None:
    """Normalize the channel count for an explicit mono or stereo layout."""
    if layout == "mono":
        return 1
    if layout == "stereo":
        return 2
    return channels


def _echo_reverb(
    by_name: dict[str, BaseModel],
    rng: random.Random,
    draws: dict[str, AudioDraw],
) -> None:
    """Draw the mutually exclusive echo/reverb pair in donor order."""
    echo = cast(AudioEchoParams, by_name["audio_echo"]) if "audio_echo" in by_name else None
    reverb = cast(AudioReverbParams, by_name["audio_reverb"]) if "audio_reverb" in by_name else None
    if echo is None and reverb is None:
        return
    echo_draw, reverb_draw = draw_echo_reverb(echo, reverb, rng)
    if echo_draw is not None:
        draws["audio_echo"] = echo_draw
    if reverb_draw is not None:
        draws["audio_reverb"] = reverb_draw
