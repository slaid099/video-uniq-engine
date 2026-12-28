"""Deterministic external ``audio_replace`` pre-pass planning.

The donor drew the replacement probability from ``seed + 1200`` and the file
from the sorted pool with the plain job seed. This module keeps both streams:
the probability and its roll are drawn first, followed by the donor-range
channel-skip threshold and roll, then the explicit mix strength, then the
selected asset is the donor ``random.Random(seed).choice(sorted(files))``.
The render service runs the pre-pass with ``-stream_loop -1``, ``-map 0:v``,
``-c:v copy`` and one normalized audio stream. A strength below ``1.0`` mixes
the source and asset tracks with weights ``1-strength``/``strength``.
"""

from __future__ import annotations

import random

from video_uniq_engine.effects.config import choose_audio_asset
from video_uniq_engine.effects.params import effect_seed
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.audio_models import ReplaceRolls
from video_uniq_engine.schemas.effect.audio_params import AudioReplaceParams
from video_uniq_engine.schemas.effect.models import (
    AudioReplacePrepass,
    EffectContext,
    EffectPlan,
)
from video_uniq_engine.schemas.media.assets import AudioAssetRecord
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "REPLACE_NAME",
    "mixes_source",
    "plan_audio_replace",
    "replace_audio_filter",
    "replace_prepass_graph",
]

REPLACE_NAME = "audio_replace"
_FALLBACK_SAMPLE_RATE = 48000
_FALLBACK_CHANNELS = 2


def plan_audio_replace(context: EffectContext, params: AudioReplaceParams) -> EffectPlan:
    """Plan the external replacement pre-pass, or an explicit skip.

    The donor probability/roll stay the first two draws of ``seed + 1200``.
    The channel-skip threshold/roll and the explicit strength follow them in
    the same stream, before any asset access. ``audio_replace_required`` only
    escalates an unusable pool when the replacement would run; probability and
    channel skips remain intentional deterministic no-ops.
    """
    if not params.audio_replace_enabled:
        return _disabled_plan(context, params)
    rolls = _draw_rolls(context.seed, params)
    if _probability_skip(rolls.roll, rolls.probability):
        return _skip_plan(context, params, "probability_skip", rolls)
    if rolls.skip_roll < rolls.skip_threshold:
        return _skip_plan(context, params, "channel_skip", rolls)
    if rolls.strength == 0.0:
        return _skip_plan(context, params, "zero_strength", rolls)
    choice = choose_audio_asset(params.audio_replace_dir, rng=random.Random(context.seed))
    if choice.asset is None:
        return _missing_asset_plan(context, params, choice.reason, rolls)
    return _applied_plan(context, params, _prepass(context, params, choice.asset, rolls))


def _probability_skip(roll: float, probability: float) -> bool:
    """Apply the shared audio rule: skip when the roll reaches the probability."""
    return roll >= probability


def _missing_asset_plan(
    context: EffectContext,
    params: AudioReplaceParams,
    reason: str | None,
    rolls: ReplaceRolls,
) -> EffectPlan:
    """Raise for a required pool or record the deterministic asset skip."""
    reason = reason or "asset_missing"
    if params.audio_replace_required:
        raise EngineError(
            "audio_asset_invalid" if reason == "asset_invalid" else "audio_asset_missing",
            f"required audio replacement asset is unavailable: {reason}",
        )
    return _skip_plan(context, params, reason, rolls)


def _applied_plan(
    context: EffectContext,
    params: AudioReplaceParams,
    prepass: AudioReplacePrepass,
) -> EffectPlan:
    """Build the plan that declares the replacement audio stream."""
    entry = _entry(params, prepass)
    return EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=context.input_duration,
        geometry=None,
        qc_profile=QcProfile(
            expected_audio_streams=1,
            expected_audio_duration=context.input_duration,
            expected_audio_sample_rate=prepass.output_sample_rate,
            expected_audio_channels=prepass.output_channels,
            expected_audio_channel_layout=prepass.output_channel_layout,
        ),
        prepass_audio=prepass,
        applied_effects=(entry,),
        provides_audio=True,
    )


def _draw_rolls(seed: int, params: AudioReplaceParams) -> ReplaceRolls:
    """Draw donor probability/roll, channel skip, then the explicit strength."""
    rng = random.Random(effect_seed(seed, REPLACE_NAME))
    probability = rng.uniform(
        params.audio_replace_probability_min,
        params.audio_replace_probability_max,
    )
    roll = rng.random()
    skip_threshold = rng.uniform(
        params.audio_replace_channel_skip_min,
        params.audio_replace_channel_skip_max,
    )
    skip_roll = rng.random()
    strength = rng.uniform(
        params.audio_replace_strength_min,
        params.audio_replace_strength_max,
    )
    return ReplaceRolls(
        probability=probability,
        roll=roll,
        skip_threshold=skip_threshold,
        skip_roll=skip_roll,
        strength=strength,
    )


def _prepass(
    context: EffectContext,
    params: AudioReplaceParams,
    asset: AudioAssetRecord,
    rolls: ReplaceRolls,
) -> AudioReplacePrepass:
    """Resolve the exact pre-pass input, asset and normalized output contract."""
    source = context.source
    output_rate = source.audio_sample_rate or _FALLBACK_SAMPLE_RATE
    output_channels = source.audio_channels or _FALLBACK_CHANNELS
    output_layout = _output_layout(source.audio_channel_layout, output_channels)
    return AudioReplacePrepass(
        asset_path=asset.path,
        asset_id=asset.asset_id,
        asset_sha256=asset.sha256,
        asset_duration=asset.duration,
        asset_sample_rate=asset.sample_rate,
        asset_channels=asset.channels,
        asset_channel_layout=asset.channel_layout,
        source_sample_rate=source.audio_sample_rate,
        source_channels=source.audio_channels,
        source_channel_layout=source.audio_channel_layout,
        output_sample_rate=output_rate,
        output_channels=output_channels,
        output_channel_layout=output_layout,
        duration=context.input_duration,
        strength=rolls.strength,
        probability=rolls.probability,
        roll=rolls.roll,
        skip_threshold=rolls.skip_threshold,
        skip_roll=rolls.skip_roll,
        required=params.audio_replace_required,
    )


def _entry(params: AudioReplaceParams, prepass: AudioReplacePrepass) -> AppliedEffect:
    """Build the manifest entry with the asset digest and measured properties."""
    payload = params.model_dump(mode="json")
    payload.update(
        strength=round(prepass.strength, 6),
        probability=round(prepass.probability, 6),
        roll=round(prepass.roll, 6),
        skip_threshold=round(prepass.skip_threshold, 6),
        skip_roll=round(prepass.skip_roll, 6),
        asset_id=prepass.asset_id,
        asset_sha256=prepass.asset_sha256,
        asset_duration=round(prepass.asset_duration, 6),
        asset_sample_rate=prepass.asset_sample_rate,
        asset_channels=prepass.asset_channels,
        asset_channel_layout=prepass.asset_channel_layout,
        source_sample_rate=prepass.source_sample_rate,
        source_channels=prepass.source_channels,
        source_channel_layout=prepass.source_channel_layout,
        output_sample_rate=prepass.output_sample_rate,
        output_channels=prepass.output_channels,
        output_channel_layout=prepass.output_channel_layout,
        graph=replace_prepass_graph(prepass),
    )
    return AppliedEffect(name=REPLACE_NAME, params=payload, applied=True)


def _skip_plan(
    context: EffectContext,
    params: AudioReplaceParams,
    reason: str,
    rolls: ReplaceRolls,
) -> EffectPlan:
    """Record a deterministic replacement skip without touching video or audio."""
    payload = params.model_dump(mode="json")
    payload.update(
        strength=round(rolls.strength, 6),
        probability=round(rolls.probability, 6),
        roll=round(rolls.roll, 6),
        skip_threshold=round(rolls.skip_threshold, 6),
        skip_roll=round(rolls.skip_roll, 6),
    )
    entry = AppliedEffect(
        name=REPLACE_NAME,
        params=payload,
        applied=False,
        reason=reason,
    )
    return EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=context.input_duration,
        geometry=None,
        qc_profile=QcProfile(),
        applied_effects=(entry,),
    )


def _disabled_plan(context: EffectContext, params: AudioReplaceParams) -> EffectPlan:
    """Record an effect disabled by its typed parameters without drawing RNG."""
    entry = AppliedEffect(
        name=REPLACE_NAME,
        params=params.model_dump(mode="json"),
        applied=False,
        reason="disabled_by_default",
    )
    return EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=context.input_duration,
        geometry=None,
        qc_profile=QcProfile(),
        applied_effects=(entry,),
    )


def replace_prepass_graph(prepass: AudioReplacePrepass) -> str:
    """Describe the exact pre-pass filter and stream policy for the manifest."""
    audio_filter = replace_audio_filter(prepass)
    if mixes_source(prepass):
        return (
            f"-stream_loop -1 -map 0:v -map [aout] -c:v copy "
            f"-filter_complex {audio_filter} -c:a pcm_s16le -shortest"
        )
    return (
        f"-stream_loop -1 -map 0:v -map 1:a -c:v copy -af {audio_filter} -c:a pcm_s16le -shortest"
    )


def mixes_source(prepass: AudioReplacePrepass) -> bool:
    """Return whether the pre-pass must mix the source and asset audio tracks."""
    return 0.0 < prepass.strength < 1.0 and prepass.source_sample_rate is not None


def replace_audio_filter(prepass: AudioReplacePrepass) -> str:
    """Return the filter that normalizes the asset and optionally mixes the source."""
    if not mixes_source(prepass):
        return _asset_filter(prepass)
    branch = _mix_branch(prepass)
    weights = f"{1.0 - prepass.strength:.6f} {prepass.strength:.6f}"
    return (
        f"[0:a]{branch}[ar0];"
        f"[1:a]{branch}[ar1];"
        f"[ar0][ar1]amix=inputs=2:weights='{weights}':duration=longest:normalize=0,"
        f"apad,atrim=duration={prepass.duration:.6f},asetpts=PTS-STARTPTS[aout]"
    )


def _asset_filter(prepass: AudioReplacePrepass) -> str:
    """Return the donor asset resample to the source sample rate and layout."""
    audio_filter = f"aresample=osr={prepass.output_sample_rate}"
    if prepass.output_channel_layout is not None:
        audio_filter = f"{audio_filter}:ochl={prepass.output_channel_layout}"
    return audio_filter


def _mix_branch(prepass: AudioReplacePrepass) -> str:
    """Return one mix input normalized to the declared rate and layout."""
    branch = _asset_filter(prepass)
    branch = f"{branch},aformat=sample_rates={prepass.output_sample_rate}"
    if prepass.output_channel_layout is not None:
        branch = f"{branch}:channel_layouts={prepass.output_channel_layout}"
    return branch


def _output_layout(layout: str | None, channels: int) -> str | None:
    """Return a stable output layout for the normalized replacement audio."""
    if layout:
        return layout
    if channels == 1:
        return "mono"
    if channels == 2:
        return "stereo"
    return None
