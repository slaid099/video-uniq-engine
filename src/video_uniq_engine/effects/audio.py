"""Audio effect wave: one merged donor-order stage plus explicit skips.

Pitch, rate, volume, EQ, echo/reverb, noise, channel tools and loudnorm share
the donor ``seed + 250`` draw stream. ``audio_spectral_poison`` uses its own
``seed + 980`` stream but runs in the same audio stage after the main chain,
which is exactly the donor order. ``audio_replace`` is a separate pre-pass.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from video_uniq_engine.effects.audio_draws import AudioDraw
from video_uniq_engine.effects.audio_graph import build_audio_graph
from video_uniq_engine.effects.audio_stage import channel_layout, draw_all, filters
from video_uniq_engine.effects.group import reject_unknown_effects
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.audio_models import AudioChain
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
from video_uniq_engine.schemas.effect.models import (
    EffectContext,
    EffectDefinition,
    EffectPlan,
)
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "AUDIO_EFFECT_DEFINITIONS",
    "AUDIO_EFFECT_MODELS",
    "AUDIO_EFFECT_NAMES",
    "AUDIO_GROUP",
    "AUDIO_ORDER",
    "plan_audio_effect",
    "plan_audio_group",
]

AUDIO_GROUP = "audio"
AUDIO_ORDER = (
    "audio_pitch",
    "audio_rate",
    "audio_volume",
    "audio_bass",
    "audio_midrange",
    "audio_treble",
    "audio_echo",
    "audio_reverb",
    "audio_noise",
    "audio_stereo_swap",
    "audio_phaser",
    "audio_stereo_widen",
    "loudnorm",
    "audio_spectral_poison",
)
AUDIO_EFFECT_MODELS: dict[str, type[BaseModel]] = {
    "audio_pitch": AudioPitchParams,
    "audio_rate": AudioRateParams,
    "audio_volume": AudioVolumeParams,
    "audio_bass": AudioBassParams,
    "audio_midrange": AudioMidrangeParams,
    "audio_treble": AudioTrebleParams,
    "audio_echo": AudioEchoParams,
    "audio_reverb": AudioReverbParams,
    "audio_noise": AudioNoiseParams,
    "audio_stereo_swap": AudioStereoSwapParams,
    "audio_phaser": AudioPhaserParams,
    "audio_stereo_widen": AudioStereoWidenParams,
    "loudnorm": LoudnormParams,
    "audio_spectral_poison": AudioSpectralPoisonParams,
}
AUDIO_EFFECT_NAMES = tuple(AUDIO_EFFECT_MODELS)


def plan_audio_effect(context: EffectContext, params: BaseModel) -> EffectPlan:
    """Plan one audio effect through the shared donor audio stage."""
    name = next(
        (name for name, model in AUDIO_EFFECT_MODELS.items() if type(params) is model),
        None,
    )
    if name is None:
        raise EngineError("invalid_effect", f"unknown audio parameters: {type(params).__name__}")
    return plan_audio_group(context, ((name, params),))


def plan_audio_group(
    context: EffectContext,
    entries: Sequence[tuple[str, BaseModel]],
) -> EffectPlan:
    """Plan the audio chain in donor draw order as one filter stage."""
    if not entries:
        raise EngineError("invalid_job", "audio group requires at least one effect")
    by_name = dict(entries)
    reject_unknown_effects(by_name, len(entries), AUDIO_EFFECT_MODELS, AUDIO_GROUP)
    if not context.has_audio or not context.source.has_audio:
        return _no_audio_plan(context, entries)
    draws = draw_all(context, by_name)
    fragments = filters(draws)
    noise = draws["audio_noise"].noise if "audio_noise" in draws else None
    spectral = draws["audio_spectral_poison"].spectral if "audio_spectral_poison" in draws else None
    chain = AudioChain(
        pre_noise=tuple(fragments["pre_noise"]),
        noise=noise,
        post_noise=tuple(fragments["post_noise"]),
        spectral=spectral,
    )
    sample_rate = context.source.audio_sample_rate or 48000
    graph = build_audio_graph(chain, duration=context.input_duration, sample_rate=sample_rate)
    applied = tuple(_entry(name, params, draws[name]) for name, params in entries)
    return _audio_plan(context, graph, applied, draws, sample_rate)


def _audio_plan(
    context: EffectContext,
    graph: str | None,
    applied: tuple[AppliedEffect, ...],
    draws: dict[str, AudioDraw],
    sample_rate: int,
) -> EffectPlan:
    """Build the plan that preserves one audio stream and its properties."""
    source = context.source
    layout = channel_layout(source.audio_channel_layout, source.audio_channels)
    channels = _channel_count(layout, source.audio_channels)
    if _forces_stereo(draws):
        layout = "stereo"
        channels = 2
    qc_profile = QcProfile(expected_audio_streams=1)
    if graph is not None:
        qc_profile = QcProfile(
            expected_audio_streams=1,
            expected_audio_duration=context.input_duration,
            expected_audio_sample_rate=sample_rate,
            expected_audio_channels=channels,
            expected_audio_channel_layout=layout,
        )
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=context.input_duration,
        geometry=None,
        qc_profile=qc_profile,
        applied_effects=applied,
    )


def _no_audio_plan(
    context: EffectContext,
    entries: Sequence[tuple[str, BaseModel]],
) -> EffectPlan:
    """Record every audio-only effect as an explicit ``no_audio`` skip.

    No audio expectation is declared here: a silent source may still receive a
    stream from an earlier ``audio_replace`` pre-pass, and that plan owns the
    real expected stream count and properties.
    """
    applied = tuple(
        AppliedEffect(
            name=name,
            params=params.model_dump(mode="json"),
            applied=False,
            reason="no_audio",
        )
        for name, params in entries
    )
    return EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=context.input_duration,
        geometry=None,
        qc_profile=QcProfile(),
        applied_effects=applied,
    )


def _entry(name: str, params: BaseModel, draw: AudioDraw) -> AppliedEffect:
    """Build one manifest entry from typed params and resolved draws."""
    data = params.model_dump(mode="json")
    data.update(draw.resolved)
    return AppliedEffect(
        name=name,
        params=data,
        applied=draw.applied,
        reason=None if draw.applied else draw.reason,
    )


def _forces_stereo(draws: dict[str, AudioDraw]) -> bool:
    """Return whether an applied branch explicitly converts to stereo."""
    return any(
        draws.get(name, AudioDraw()).applied for name in ("audio_noise", "audio_stereo_swap")
    )


def _channel_count(layout: str | None, channels: int | None) -> int | None:
    """Resolve a probed channel count from a layout or the probe itself."""
    if layout == "mono":
        return 1
    if layout == "stereo":
        return 2
    return channels


AUDIO_EFFECT_DEFINITIONS: dict[str, EffectDefinition] = {
    name: EffectDefinition(
        params_model=model,
        planner=plan_audio_effect,
        group=AUDIO_GROUP,
    )
    for name, model in AUDIO_EFFECT_MODELS.items()
}
