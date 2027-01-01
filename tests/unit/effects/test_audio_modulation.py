"""Unit tests for the clean ``audio_modulation`` effect."""

from __future__ import annotations

import random
from pathlib import Path

import pytest
from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects import compose_filter
from video_uniq_engine.effects.audio_modulation import (
    EFFECT_NAME,
    draw_modulation,
    plan_audio_modulation,
)
from video_uniq_engine.effects.params import SEED_OFFSETS
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import build_profile
from video_uniq_engine.schemas.effect.audio_params import AudioModulationParams
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo


def _params(**overrides: object) -> AudioModulationParams:
    """Build params with the production gates forced open."""
    values: dict[str, object] = {
        "audio_modulation_probability_min": 1.0,
        "audio_modulation_probability_max": 1.0,
        "audio_modulation_channel_skip_min": 0.0,
        "audio_modulation_channel_skip_max": 0.0,
    }
    values.update(overrides)
    return AudioModulationParams.model_validate(values)


def _strong(**overrides: object) -> AudioModulationParams:
    """Build one non-trivial value set that changes every graph stage."""
    values: dict[str, object] = {
        "audio_modulation_depth_min": 0.6,
        "audio_modulation_depth_max": 0.6,
        "audio_modulation_rate_min": 5.5,
        "audio_modulation_rate_max": 5.5,
        "audio_modulation_echo_decay_min": 0.5,
        "audio_modulation_echo_decay_max": 0.5,
        "audio_modulation_reverb_room_min": 0.55,
        "audio_modulation_reverb_room_max": 0.55,
        "audio_modulation_compression_ratio_min": 5.0,
        "audio_modulation_compression_ratio_max": 5.0,
    }
    values.update(overrides)
    return _params(**values)


def _graph(seed: int, params: AudioModulationParams) -> str | None:
    """Plan one render and return its audio graph."""
    return plan_audio_modulation(context(seed=seed), params).filter_complex


def test_probability_is_only_a_gate() -> None:
    """Zero probability skips, one always applies and equality skips."""
    skipped, plan = draw_modulation(
        _params(audio_modulation_probability_min=0.0, audio_modulation_probability_max=0.0),
        random.Random(1),
    )
    assert skipped.applied is False
    assert skipped.reason == "probability_skip"
    assert plan is None

    applied, plan = draw_modulation(_params(), random.Random(1))
    assert applied.applied is True
    assert applied.reason is None
    assert plan is not None

    equality_rng = random.Random(2)
    equality_rng.random = lambda: 0.5  # type: ignore[method-assign]
    equality, plan = draw_modulation(
        _params(audio_modulation_probability_min=0.5, audio_modulation_probability_max=0.5),
        equality_rng,
    )
    assert equality.reason == "probability_skip"
    assert plan is None


def test_disabled_and_channel_skip_are_explicit_skips() -> None:
    """The optional enabled flag and the channel gate never draw parameters."""
    draw, plan = draw_modulation(
        _params(audio_modulation_enabled=False),
        random.Random(3),
    )
    assert (draw.applied, draw.reason, plan) == (False, "disabled_by_default", None)

    skip_rng = random.Random(4)
    skip_rng.random = lambda: 0.0  # type: ignore[method-assign]
    draw, plan = draw_modulation(
        _params(
            audio_modulation_channel_skip_min=0.5,
            audio_modulation_channel_skip_max=0.5,
        ),
        skip_rng,
    )
    assert (draw.applied, draw.reason, plan) == (False, "channel_skip", None)


def test_same_seed_replays_and_another_seed_differs() -> None:
    """Seed determinism covers every drawn value, not just the graph."""
    params = _params(
        audio_modulation_depth_min=0.2,
        audio_modulation_depth_max=0.6,
        audio_modulation_rate_min=1.0,
        audio_modulation_rate_max=6.0,
        audio_modulation_echo_decay_min=0.1,
        audio_modulation_echo_decay_max=0.5,
        audio_modulation_reverb_room_min=0.1,
        audio_modulation_reverb_room_max=0.6,
        audio_modulation_compression_ratio_min=2.5,
        audio_modulation_compression_ratio_max=5.5,
    )
    first = _graph(7, params)
    second = _graph(7, params)
    other = _graph(8, params)

    assert first == second
    assert first != other


def test_parameter_values_change_the_graph_and_stay_in_the_schema() -> None:
    """Each weak/medium/strong value set renders a distinct audio graph."""
    weak = plan_audio_modulation(
        context(seed=7),
        _strong(
            audio_modulation_depth_min=0.2,
            audio_modulation_depth_max=0.2,
            audio_modulation_echo_decay_min=0.1,
            audio_modulation_echo_decay_max=0.1,
            audio_modulation_reverb_room_min=0.1,
            audio_modulation_reverb_room_max=0.1,
            audio_modulation_compression_ratio_min=2.5,
            audio_modulation_compression_ratio_max=2.5,
        ),
    )
    medium = plan_audio_modulation(context(seed=7), _strong())
    strong = plan_audio_modulation(
        context(seed=7),
        _strong(
            audio_modulation_depth_min=0.7,
            audio_modulation_depth_max=0.7,
            audio_modulation_echo_decay_min=0.6,
            audio_modulation_echo_decay_max=0.6,
            audio_modulation_reverb_room_min=0.7,
            audio_modulation_reverb_room_max=0.7,
            audio_modulation_compression_ratio_min=6.0,
            audio_modulation_compression_ratio_max=6.0,
        ),
    )

    graphs = {weak.filter_complex, medium.filter_complex, strong.filter_complex}
    assert None not in graphs
    assert len(graphs) == 3
    for plan, ratio in ((weak, 2.5), (medium, 5.0), (strong, 6.0)):
        entry = plan.applied_effects[0]
        assert entry.params["compression_ratio"] == ratio
        assert 2.0 <= entry.params["compression_ratio"] <= 6.0


def test_graph_is_clean_and_restores_the_audio_contract() -> None:
    """The graph modulates and echoes but never adds noise or drops the track."""
    plan = plan_audio_modulation(context(seed=7, duration=5.0), _strong())
    graph = plan.filter_complex
    assert graph is not None
    assert graph.startswith("[vin]null[vout];")
    assert "vibrato=f=5.500000:d=0.600000" in graph
    assert "tremolo=f=6.875000:d=0.300000" in graph
    assert graph.count("aecho=") == 3
    assert "acompressor=threshold=-18dB:ratio=5.000000" in graph
    assert "alimiter=limit=0.95" in graph
    assert "anoisesrc" not in graph and "amix" not in graph and "audio_replace" not in graph
    assert graph.endswith("aresample=48000,apad,atrim=duration=5.000000,asetpts=PTS-STARTPTS[aout]")
    entry = plan.applied_effects[0]
    assert entry.params["depth"] == 0.6
    assert entry.params["rate"] == 5.5
    assert entry.params["echo_decay"] == 0.5
    assert entry.params["reverb_room"] == 0.55
    assert entry.params["compression_ratio"] == 5.0
    assert entry.params["tremolo_depth"] == 0.3
    assert entry.params["tremolo_rate"] == 6.875


def test_applied_entry_matches_the_manifest_contract() -> None:
    """The manifest carries rounded values, the modify marker and no assets."""
    entry = plan_audio_modulation(context(seed=9), _strong()).applied_effects[0]
    assert entry.name == EFFECT_NAME
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["audio"] == "modify"
    for key in ("depth", "rate", "echo_decay", "reverb_room", "compression_ratio"):
        assert entry.params[key] == round(entry.params[key], 6)
    assert not any(token in key for key in entry.params for token in ("asset", "replace", "dir"))


def test_silent_source_is_an_explicit_no_audio_skip() -> None:
    """A source without audio records ``no_audio`` instead of a graph."""
    plan = plan_audio_modulation(context(has_audio=False), _strong())
    entry = plan.applied_effects[0]
    assert (entry.applied, entry.reason, plan.filter_complex) == (False, "no_audio", None)


def test_registry_grows_to_sixty_seven_without_touching_existing_effects() -> None:
    """The registry keeps every existing effect and adds exactly the new one."""
    definition = EFFECT_REGISTRY[EFFECT_NAME]
    assert len(EFFECT_REGISTRY) == 67
    assert definition.params_model is AudioModulationParams
    assert definition.group is None
    assert EFFECT_REGISTRY["audio_time_warp"].group is None
    assert "audio_replace" in EFFECT_REGISTRY
    assert "audio_spectral_poison" in EFFECT_REGISTRY
    assert EFFECT_REGISTRY["audio_pitch"].group == "audio"


def test_seed_offset_is_unique_and_the_effect_is_not_a_prepass() -> None:
    """The effect owns one namespace and never declares a pre-pass."""
    offset = SEED_OFFSETS[EFFECT_NAME]
    assert list(SEED_OFFSETS.values()).count(offset) == 1
    plan = plan_audio_modulation(context(seed=7), _strong())
    assert plan.prepass_filter_complex is None
    assert plan.prepass_dct is None
    assert plan.prepass_audio is None
    assert plan.provides_audio is False


def _media() -> MediaInfo:
    """Build a 1080x1920 source description for profile planning."""
    return MediaInfo(
        path=Path("input.mov"),
        duration=5.2,
        width=1080,
        height=1920,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=5.2,
        audio_duration=5.2,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        pix_fmt="yuv420p",
        audio_sample_rate=48000,
        audio_channels=2,
        audio_channel_layout="stereo",
    )


def test_combines_with_a_video_cascade_that_starts_with_dct_perturb() -> None:
    """A profile may put the one DCT pre-pass first and the modulation after it."""
    profile = build_profile(
        "test/modulation-dct",
        (
            ProfileEffect(
                name="dct_perturb",
                params={
                    "dct_perturb_channel_skip_min": 0.0,
                    "dct_perturb_channel_skip_max": 0.0,
                },
            ),
            ProfileEffect(name=EFFECT_NAME, params=_strong().model_dump(mode="json")),
        ),
    )
    plan = plan_profile(_media(), profile, 42, "7.0.2")
    graph = compose_filter(plan.plans, has_audio=True)

    assert plan.prepass_dct is not None
    assert plan.prepass_filter_complex is None
    assert plan.prepass_audio is None
    assert [entry.name for entry in plan.effects] == ["dct_perturb", EFFECT_NAME]
    assert all(entry.applied for entry in plan.effects)
    assert "vibrato=" in graph and "aecho=" in graph
    assert graph.endswith("[aout]")


@pytest.mark.parametrize("depth", [0.1, 0.4, 0.7])
def test_depth_stays_inside_the_natural_window(depth: float) -> None:
    """Every accepted depth resolves to the same value with no extra scaling."""
    params = _params(
        audio_modulation_depth_min=depth,
        audio_modulation_depth_max=depth,
    )
    plan = plan_audio_modulation(context(seed=7), params)
    entry = plan.applied_effects[0]
    assert entry.params["depth"] == depth
    assert f"vibrato=f=4.000000:d={depth:.6f}" in str(plan.filter_complex)
