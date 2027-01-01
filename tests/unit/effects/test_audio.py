"""Unit tests for the audio wave: draws, graph order, skips and mono rules."""

from __future__ import annotations

import pytest
from tests.unit.effects.audio_helpers import (
    context,
    entries_by_name,
    forced_entries,
    replay_main,
)
from tests.unit.effects.audio_skip_cases import skip_entries

from video_uniq_engine.effects.audio import (
    AUDIO_EFFECT_MODELS,
    AUDIO_EFFECT_NAMES,
    plan_audio_group,
)
from video_uniq_engine.effects.params import effect_seed, ffmpeg_seed
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.schemas.effect.audio_params import (
    AudioEchoParams,
    AudioNoiseParams,
    AudioReverbParams,
    AudioSpectralPoisonParams,
    AudioStereoWidenParams,
)

_EXPECTED_NAMES = {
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
    "audio_replace",
}


def test_catalog_contains_each_audio_effect_exactly_once() -> None:
    """Every audio name is registered once, with one typed model per name."""
    assert set(AUDIO_EFFECT_NAMES) | {"audio_replace"} == _EXPECTED_NAMES
    assert len(AUDIO_EFFECT_NAMES) == 14
    assert len(AUDIO_EFFECT_MODELS) == 14
    assert sum(name in EFFECT_REGISTRY for name in _EXPECTED_NAMES) == 15
    assert EFFECT_REGISTRY["audio_pitch"].group == "audio"
    assert EFFECT_REGISTRY["audio_replace"].group is None


def test_quiet_bed_is_a_separate_audio_stage_and_not_the_merged_group() -> None:
    """The standalone quiet bed is registered once without joining the chain."""
    assert "audio_quiet_bed" in EFFECT_REGISTRY
    assert "audio_quiet_bed" not in AUDIO_EFFECT_MODELS
    assert EFFECT_REGISTRY["audio_quiet_bed"].group is None
    assert len(EFFECT_REGISTRY) == 67
    assert len(AUDIO_EFFECT_NAMES) == 14
    assert EFFECT_REGISTRY["audio_time_warp"].group is None


def test_main_chain_replays_the_donor_draw_order() -> None:
    """The shared ``seed + 250`` stream resolves values in donor order."""
    plan_context = context()
    expected = replay_main(plan_context.seed)
    entries = entries_by_name(plan_audio_group(plan_context, forced_entries()))

    assert entries["audio_pitch"].params["pitch_ratio"] == round(expected["pitch"], 6)
    assert entries["audio_rate"].params["rate"] == round(expected["rate"], 6)
    assert entries["audio_volume"].params["volume"] == round(expected["volume"], 6)
    assert entries["audio_bass"].params["gain"] == round(expected["bass"], 6)
    assert entries["audio_midrange"].params["gain"] == round(expected["midrange"], 6)
    assert entries["audio_treble"].params["gain"] == round(expected["treble"], 6)
    assert entries["audio_echo"].params["delay_ms"] == expected["echo_delay"]
    assert entries["audio_echo"].params["decay"] == round(expected["echo_decay"], 6)
    assert entries["audio_noise"].params["level"] == round(expected["noise_level"], 6)
    assert entries["audio_stereo_widen"].params["multiplier"] == round(expected["widen"], 6)
    assert entries["loudnorm"].params["i"] == round(expected["loudnorm_i"], 6)
    assert entries["loudnorm"].params["tp"] == round(expected["loudnorm_tp"], 6)
    assert entries["loudnorm"].params["lra"] == round(expected["loudnorm_lra"], 6)


def test_echo_keeps_reverb_out_without_consuming_its_draws() -> None:
    """An active echo marks reverb as mutex instead of drawing it."""
    plan = plan_audio_group(context(), forced_entries())
    entries = entries_by_name(plan)

    assert entries["audio_echo"].applied is True
    assert entries["audio_reverb"].applied is False
    assert entries["audio_reverb"].reason == "mutex_echo"
    assert plan.filter_complex is not None
    assert plan.filter_complex.count("aecho=") == 1


def test_reverb_applies_when_echo_is_skipped() -> None:
    """A skipped echo leaves the reverb branch to draw and apply."""
    plan = plan_audio_group(
        context(),
        (
            (
                "audio_echo",
                AudioEchoParams(
                    audio_echo_probability_min=0.0,
                    audio_echo_probability_max=0.0,
                ),
            ),
            (
                "audio_reverb",
                AudioReverbParams(
                    audio_reverb_probability_min=1.0,
                    audio_reverb_probability_max=1.0,
                ),
            ),
        ),
    )
    entries = entries_by_name(plan)

    assert entries["audio_echo"].reason == "probability_skip"
    assert entries["audio_reverb"].applied is True
    assert 80 <= entries["audio_reverb"].params["delay_ms"] <= 150
    assert 0.05 <= entries["audio_reverb"].params["decay"] <= 0.1
    assert "in_gain=0.800000:out_gain=0.900000" in (plan.filter_complex or "")


def test_all_probability_branches_skip_and_leave_only_passthrough() -> None:
    """skip=0 records every skip and produces no audio filter graph."""
    plan = plan_audio_group(context(), skip_entries())

    assert plan.filter_complex is None
    assert plan.qc_profile.expected_audio_streams == 1
    assert {entry.reason for entry in plan.applied_effects} == {
        "probability_skip",
        "disabled_by_default",
        "channel_skip",
    }
    assert all(entry.applied is False for entry in plan.applied_effects)


def test_no_audio_source_skips_every_audio_only_effect() -> None:
    """A silent input never produces an audio graph or empty stream."""
    plan = plan_audio_group(context(has_audio=False), forced_entries())

    assert plan.filter_complex is None
    assert all(entry.applied is False for entry in plan.applied_effects)
    assert {entry.reason for entry in plan.applied_effects} == {"no_audio"}


def test_noise_uses_a_seeded_source_and_limits_the_mix() -> None:
    """Noise is a seeded ``anoisesrc``; ``random(0)`` is absent."""
    plan_context = context()
    params = AudioNoiseParams(
        audio_noise_probability_min=1.0,
        audio_noise_probability_max=1.0,
    )
    plan = plan_audio_group(plan_context, (("audio_noise", params),))
    seed = ffmpeg_seed(effect_seed(plan_context.seed, "audio"))
    graph = plan.filter_complex or ""

    assert "random(0)" not in graph
    assert "anoisesrc=color=white" in graph
    assert f":seed={seed}" in graph
    assert "amix=inputs=2:weights='1 1':duration=first" in graph
    assert "dropout_transition=0:normalize=0" in graph
    assert "alimiter=limit=0.95:level=0" in graph
    assert "aformat=channel_layouts=stereo" in graph
    assert plan.qc_profile.expected_audio_channels == 2


def test_spectral_skips_at_nyquist_and_uses_its_own_seed() -> None:
    """A 32 kHz source rejects 18 kHz and 48 kHz seeds with ``+980``."""
    params = AudioSpectralPoisonParams(
        audio_spectral_poison_channel_skip_min=0.0,
        audio_spectral_poison_channel_skip_max=0.0,
        audio_spectral_poison_freq_min=18000,
        audio_spectral_poison_freq_max=18000,
    )
    low_rate = plan_audio_group(
        context(sample_rate=32000),
        (("audio_spectral_poison", params),),
    )
    assert low_rate.filter_complex is None
    assert low_rate.applied_effects[0].reason == "nyquist_exceeded"

    plan_context = context(sample_rate=48000)
    plan = plan_audio_group(plan_context, (("audio_spectral_poison", params),))
    spectral_seed = ffmpeg_seed(effect_seed(plan_context.seed, "audio_spectral_poison"))
    graph = plan.filter_complex or ""
    assert plan.applied_effects[0].applied is True
    assert "anoisesrc=color=pink:amplitude=0.5" in graph
    assert f":seed={spectral_seed}" in graph
    assert "highpass=f=18000" in graph
    assert "amix=inputs=2:weights='1 1':duration=first" in graph
    assert "dropout_transition=0:normalize=0" in graph
    assert "alimiter=limit=0.95:level=0" in graph


def test_stereo_widen_limits_peaks_without_auto_level() -> None:
    """Widening can exceed full scale, so a non-normalizing limiter protects peaks."""
    params = AudioStereoWidenParams(
        audio_stereo_widen_probability_min=1.0,
        audio_stereo_widen_probability_max=1.0,
        audio_stereo_widen_min=1.4,
        audio_stereo_widen_max=1.4,
    )
    plan = plan_audio_group(context(), (("audio_stereo_widen", params),))
    graph = plan.filter_complex or ""

    assert "extrastereo=m=1.400000" in graph
    assert "alimiter=limit=0.70:level=0:latency=1" in graph


def test_spectral_channel_skip_branch() -> None:
    """skip=1 returns ``channel_skip`` without drawing frequency or level."""
    params = AudioSpectralPoisonParams(
        audio_spectral_poison_channel_skip_min=1.0,
        audio_spectral_poison_channel_skip_max=1.0,
    )
    plan = plan_audio_group(context(), (("audio_spectral_poison", params),))
    entry = plan.applied_effects[0]

    assert entry.applied is False
    assert entry.reason == "channel_skip"
    assert "frequency" not in entry.params


def test_stereo_widen_skips_mono_without_converting_it() -> None:
    """The widen branch never upmixes a mono source."""
    params = AudioStereoWidenParams(
        audio_stereo_widen_probability_min=1.0,
        audio_stereo_widen_probability_max=1.0,
    )
    plan = plan_audio_group(
        context(channels=1, layout="mono"),
        (("audio_stereo_widen", params),),
    )

    assert plan.filter_complex is None
    assert plan.applied_effects[0].reason == "mono_source"
    assert plan.qc_profile.expected_audio_channels is None


def test_echo_reverb_and_loudnorm_keep_the_donor_graph_order() -> None:
    """The merged graph orders echo, noise, stereo tools, loudnorm and trim."""
    graph = plan_audio_group(context(), forced_entries()).filter_complex or ""
    tokens = (
        "asetrate=",
        "volume=",
        "bass=",
        "equalizer=",
        "treble=",
        "aecho=",
        "anoisesrc=color=white",
        "channelmap=",
        "aphaser",
        "extrastereo=",
        "loudnorm=",
        "anoisesrc=color=pink",
        "atrim=duration=",
    )
    positions = [graph.index(token) for token in tokens]

    assert positions == sorted(positions)
    assert "measured" not in graph


def test_audio_plan_is_reproducible_for_one_context() -> None:
    """Two plans for the same context yield the same graph and params."""
    plan_context = context()
    first = plan_audio_group(plan_context, forced_entries())
    second = plan_audio_group(plan_context, forced_entries())

    assert first.filter_complex == second.filter_complex
    assert first.applied_effects == second.applied_effects
    assert first.qc_profile == second.qc_profile


@pytest.mark.parametrize("channels", [1, 2])
def test_pitch_and_rate_use_the_source_sample_rate(channels: int) -> None:
    """The resampling chain is anchored to the probed source rate."""
    layout = "mono" if channels == 1 else "stereo"
    plan = plan_audio_group(
        context(sample_rate=44100, channels=channels, layout=layout),
        forced_entries(),
    )
    graph = plan.filter_complex or ""

    assert graph.count("asetrate=44100*") == 2
    assert "aresample=44100" in graph
    assert plan.qc_profile.expected_audio_sample_rate == 44100


def test_audio_replace_stays_a_separate_prepass_with_strength_parameters() -> None:
    """The replacement keeps its own model and never joins the audio group."""
    assert "audio_replace" not in AUDIO_EFFECT_MODELS
    definition = EFFECT_REGISTRY["audio_replace"]
    assert definition.group is None
    fields = set(definition.params_model.model_fields)
    assert {"audio_replace_strength_min", "audio_replace_strength_max"} <= fields
    assert {"audio_replace_probability_min", "audio_replace_probability_max"} <= fields


def test_modulation_stays_out_of_the_merged_audio_group() -> None:
    """The clean modulation effect owns its stage and keeps the catalog at 67."""
    assert len(EFFECT_REGISTRY) == 67
    assert len(AUDIO_EFFECT_NAMES) == 14
    assert "audio_modulation" not in AUDIO_EFFECT_MODELS
    assert EFFECT_REGISTRY["audio_modulation"].group is None
    assert "audio_chorus" not in AUDIO_EFFECT_MODELS
    assert EFFECT_REGISTRY["audio_chorus"].group is None
    assert "audio_flanger" not in AUDIO_EFFECT_MODELS
    assert EFFECT_REGISTRY["audio_flanger"].group is None
