"""Unit tests for the clean ``audio_quiet_bed`` effect."""

from __future__ import annotations

import random
from pathlib import Path

import pytest
from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects import compose_filter
from video_uniq_engine.effects.audio_quiet_bed import (
    EFFECT_NAME,
    draw_quiet_bed,
    plan_audio_quiet_bed,
    quiet_bed_graph,
)
from video_uniq_engine.effects.params import SEED_OFFSETS
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import build_profile
from video_uniq_engine.schemas.effect.audio_params import AudioQuietBedParams
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo


def _params(**overrides: object) -> AudioQuietBedParams:
    """Build params with the production gate forced open."""
    values: dict[str, object] = {
        "audio_quiet_bed_probability_min": 1.0,
        "audio_quiet_bed_probability_max": 1.0,
    }
    values.update(overrides)
    return AudioQuietBedParams.model_validate(values)


def _graph(seed: int, params: AudioQuietBedParams) -> str | None:
    """Plan one render and return its audio graph."""
    plan = plan_audio_quiet_bed(context(seed=seed), params)
    return plan.filter_complex


def test_probability_is_only_a_gate() -> None:
    """Zero probability skips, one always applies and equality skips."""
    skipped, plan = draw_quiet_bed(
        _params(
            audio_quiet_bed_probability_min=0.0,
            audio_quiet_bed_probability_max=0.0,
        ),
        random.Random(1),
        duration=3.0,
        sample_rate=48000,
        channel_layout="stereo",
    )
    assert skipped.applied is False
    assert skipped.reason == "probability_skip"
    assert plan is None

    applied, plan = draw_quiet_bed(
        _params(),
        random.Random(1),
        duration=3.0,
        sample_rate=48000,
        channel_layout="stereo",
    )
    assert applied.applied is True
    assert applied.reason is None
    assert plan is not None
    assert applied.resolved["level"] == 0.175

    equality_rng = random.Random(2)
    equality_rng.random = lambda: 0.5  # type: ignore[method-assign]
    equality, plan = draw_quiet_bed(
        _params(
            audio_quiet_bed_probability_min=0.5,
            audio_quiet_bed_probability_max=0.5,
        ),
        equality_rng,
        duration=3.0,
        sample_rate=48000,
        channel_layout="stereo",
    )
    assert equality.reason == "probability_skip"
    assert plan is None


def test_disabled_effect_is_an_explicit_skip() -> None:
    """The optional enabled flag keeps the default-on contract."""
    draw, plan = draw_quiet_bed(
        _params(audio_quiet_bed_enabled=False),
        random.Random(3),
        duration=3.0,
        sample_rate=48000,
        channel_layout="stereo",
    )
    assert (draw.applied, draw.reason, plan) == (False, "disabled_by_default", None)


def test_level_changes_the_bed_within_the_schema_interval() -> None:
    """Every level changes the mix weight and stays inside 10..25 percent."""
    graphs = {}
    for level in (0.10, 0.175, 0.25):
        params = _params(
            audio_quiet_bed_level_min=level,
            audio_quiet_bed_level_max=level,
        )
        plan = plan_audio_quiet_bed(context(seed=7), params)
        graph = plan.filter_complex
        assert graph is not None
        assert f"volume={level:.6f}" in graph
        assert "volume=1.0" in graph
        graphs[level] = graph
    assert len(set(graphs.values())) == 3


def test_same_seed_replays_and_another_seed_differs() -> None:
    """Seed determinism fixes the chord while another seed changes it."""
    params = _params(
        audio_quiet_bed_level_min=0.2,
        audio_quiet_bed_level_max=0.2,
    )
    first = _graph(7, params)
    second = _graph(7, params)
    other = _graph(8, params)

    assert first == second
    assert first != other


def test_graph_keeps_the_source_and_adds_a_clean_pad() -> None:
    """The graph mixes the full source with a synthesized non-noisy pad."""
    plan = plan_audio_quiet_bed(context(seed=7, duration=5.0), _params())
    graph = plan.filter_complex
    assert graph is not None
    assert graph.startswith("[vin]null[vout];")
    assert "aevalsrc=" in graph
    assert "sin(2*PI*" in graph
    assert "[ain]volume=1.0[aqborig]" in graph
    assert "amix=inputs=2:duration=first" in graph
    assert "normalize=0" in graph
    assert graph.endswith("[aout]")
    assert "anoisesrc" not in graph
    assert "audio_noise" not in graph
    assert "audio_replace" not in graph
    entry = plan.applied_effects[0]
    assert entry.params["level"] == 0.175
    assert 0.10 <= entry.params["level"] <= 0.25
    assert entry.params["root"] in (174.614, 196.0, 220.0, 246.942)


def test_silent_source_is_an_explicit_no_audio_skip() -> None:
    """A source without audio records ``no_audio`` instead of a graph."""
    plan = plan_audio_quiet_bed(context(has_audio=False), _params())
    entry = plan.applied_effects[0]
    assert (entry.applied, entry.reason, plan.filter_complex) == (False, "no_audio", None)


def test_applied_entry_matches_the_manifest_contract() -> None:
    """The manifest carries rounded parameters and no asset fields."""
    params = _params(
        audio_quiet_bed_level_min=0.1234567,
        audio_quiet_bed_level_max=0.1234567,
    )
    entry = plan_audio_quiet_bed(context(seed=9), params).applied_effects[0]
    assert entry.name == EFFECT_NAME
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["level"] == round(entry.params["level"], 6)
    assert entry.params["level"] == 0.123457
    assert not any(token in key for key in entry.params for token in ("asset", "dir", "replace"))


def test_graph_keeps_layout_and_duration_for_mono() -> None:
    """A mono source keeps its layout and the exact duration in the graph."""
    plan = plan_audio_quiet_bed(
        context(seed=7, channels=1, layout="mono", duration=2.5),
        _params(),
    )
    graph = plan.filter_complex
    assert graph is not None
    assert "channel_layouts=mono" in graph
    assert "atrim=duration=2.500000" in graph
    profile = plan.qc_profile
    assert profile.expected_audio_channels == 1
    assert profile.expected_audio_channel_layout == "mono"


def test_quiet_bed_graph_is_stable_for_a_fixed_plan() -> None:
    """The standalone graph helper renders the same labels and tail."""
    _, bed = draw_quiet_bed(
        _params(),
        random.Random(5),
        duration=1.5,
        sample_rate=44100,
        channel_layout="stereo",
    )
    assert bed is not None
    graph = quiet_bed_graph(bed)
    assert graph.count("[aqbbed]") == 2
    assert "s=44100:d=1.500000" in graph
    assert "volume=0.175000" in graph
    assert "aformat=sample_rates=44100:channel_layouts=stereo[aout]" in graph


def test_registry_grows_to_sixty_seven_without_touching_existing_effects() -> None:
    """The registry keeps every existing effect and adds exactly the new one."""
    definition = EFFECT_REGISTRY[EFFECT_NAME]
    assert len(EFFECT_REGISTRY) == 67
    assert definition.params_model is AudioQuietBedParams
    assert definition.group is None
    assert "audio_time_warp" in EFFECT_REGISTRY
    assert "audio_replace" in EFFECT_REGISTRY
    assert "audio_spectral_poison" in EFFECT_REGISTRY
    assert EFFECT_REGISTRY["audio_pitch"].group == "audio"


def test_seed_offset_is_unique_and_the_effect_is_not_a_prepass() -> None:
    """The effect owns one namespace and never declares a pre-pass."""
    offset = SEED_OFFSETS[EFFECT_NAME]
    assert list(SEED_OFFSETS.values()).count(offset) == 1
    plan = plan_audio_quiet_bed(context(seed=7), _params())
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
    """A profile may put the one DCT pre-pass first and the bed after it."""
    profile = build_profile(
        "test/quiet-bed-dct",
        (
            ProfileEffect(
                name="dct_perturb",
                params={
                    "dct_perturb_channel_skip_min": 0.0,
                    "dct_perturb_channel_skip_max": 0.0,
                },
            ),
            ProfileEffect(name=EFFECT_NAME, params=_level_params(0.2)),
        ),
    )
    plan = plan_profile(_media(), profile, 42, "7.0.2")
    graph = compose_filter(plan.plans, has_audio=True)

    assert plan.prepass_dct is not None
    assert plan.prepass_filter_complex is None
    assert plan.prepass_audio is None
    assert [entry.name for entry in plan.effects] == ["dct_perturb", EFFECT_NAME]
    assert all(entry.applied for entry in plan.effects)
    assert "aevalsrc=" in graph and "amix=inputs=2" in graph
    assert graph.endswith("[aout]")


def _level_params(value: float) -> dict[str, float]:
    """Return forced quiet-bed parameters for composition tests."""
    return {
        "audio_quiet_bed_probability_min": 1.0,
        "audio_quiet_bed_probability_max": 1.0,
        "audio_quiet_bed_level_min": value,
        "audio_quiet_bed_level_max": value,
    }


@pytest.mark.parametrize("level", [0.10, 0.15, 0.175, 0.25])
def test_level_stays_inside_the_schema(level: float) -> None:
    """Every accepted level resolves to the same value in the manifest."""
    params = _params(
        audio_quiet_bed_level_min=level,
        audio_quiet_bed_level_max=level,
    )
    entry = plan_audio_quiet_bed(context(seed=7), params).applied_effects[0]
    assert entry.params["level"] == level
