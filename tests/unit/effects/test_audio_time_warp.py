"""Unit tests for the clean ``audio_time_warp`` effect."""

from __future__ import annotations

import random
from pathlib import Path

import pytest
from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects import compose_filter
from video_uniq_engine.effects.audio_time_warp import (
    EFFECT_NAME,
    draw_time_warp,
    plan_audio_time_warp,
    time_warp_graph,
)
from video_uniq_engine.effects.params import SEED_OFFSETS
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import build_profile
from video_uniq_engine.schemas.effect.audio_params import AudioTimeWarpParams
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo


def _params(**overrides: object) -> AudioTimeWarpParams:
    """Build params with the production gate forced open."""
    values: dict[str, object] = {
        "audio_time_warp_probability_min": 1.0,
        "audio_time_warp_probability_max": 1.0,
    }
    values.update(overrides)
    return AudioTimeWarpParams.model_validate(values)


def _graph(seed: int, params: AudioTimeWarpParams) -> str | None:
    """Plan one render and return its audio graph."""
    plan = plan_audio_time_warp(context(seed=seed), params)
    return plan.filter_complex


def test_probability_is_only_a_gate() -> None:
    """Zero probability skips, one always applies and equality skips."""
    skipped, plan = draw_time_warp(
        _params(audio_time_warp_probability_min=0.0, audio_time_warp_probability_max=0.0),
        random.Random(1),
        duration=3.0,
    )
    assert skipped.applied is False
    assert skipped.reason == "probability_skip"
    assert plan is None

    applied, plan = draw_time_warp(_params(), random.Random(1), duration=3.0)
    assert applied.applied is True
    assert applied.reason is None
    assert plan is not None

    equality_rng = random.Random(2)
    equality_rng.random = lambda: 0.5  # type: ignore[method-assign]
    equality, plan = draw_time_warp(
        _params(audio_time_warp_probability_min=0.5, audio_time_warp_probability_max=0.5),
        equality_rng,
        duration=3.0,
    )
    assert equality.reason == "probability_skip"
    assert plan is None


def test_disabled_effect_is_an_explicit_skip() -> None:
    """The optional enabled flag keeps the donor default-on contract."""
    draw, plan = draw_time_warp(
        _params(audio_time_warp_enabled=False),
        random.Random(3),
        duration=3.0,
    )
    assert (draw.applied, draw.reason, plan) == (False, "disabled_by_default", None)


def test_strength_zero_is_identity_and_strength_changes_structure() -> None:
    """A zero strength leaves audio untouched; any positive strength differs."""
    identity = plan_audio_time_warp(
        context(seed=7),
        _params(
            audio_time_warp_strength_min=0.0,
            audio_time_warp_strength_max=0.0,
        ),
    )
    weak = plan_audio_time_warp(
        context(seed=7),
        _params(
            audio_time_warp_strength_min=0.35,
            audio_time_warp_strength_max=0.35,
        ),
    )
    strong = plan_audio_time_warp(
        context(seed=7),
        _params(
            audio_time_warp_strength_min=1.0,
            audio_time_warp_strength_max=1.0,
        ),
    )

    assert identity.filter_complex is None
    assert identity.applied_effects[0].applied is True
    assert identity.applied_effects[0].params["strength"] == 0.0
    assert weak.filter_complex is not None
    assert strong.filter_complex is not None
    assert weak.filter_complex != strong.filter_complex


def test_same_seed_replays_and_another_seed_differs() -> None:
    """Seed determinism makes identical jobs byte-identical inputs."""
    params = _params(
        audio_time_warp_strength_min=0.6,
        audio_time_warp_strength_max=0.6,
    )
    first = _graph(7, params)
    second = _graph(7, params)
    other = _graph(8, params)

    assert first == second
    assert first != other


def test_graph_reorders_windows_and_restores_the_contract() -> None:
    """The graph keeps windows contiguous, swaps pairs and pads to duration."""
    params = _params(
        audio_time_warp_strength_min=1.0,
        audio_time_warp_strength_max=1.0,
    )
    plan = plan_audio_time_warp(context(seed=7, duration=5.0), params)
    graph = plan.filter_complex
    assert graph is not None
    assert graph.startswith("[vin]null[vout];")
    assert "[ain]asplit=" in graph
    assert "concat=n=" in graph
    assert "afade=t=in:" in graph
    assert "anoisesrc" not in graph and "amix" not in graph
    assert graph.endswith("aresample=48000,apad,atrim=duration=5.000000,asetpts=PTS-STARTPTS[aout]")
    entry = plan.applied_effects[0]
    assert entry.params["strength"] == 1.0
    assert entry.params["window"] == 0.2
    assert entry.params["segments"] > 2


def test_too_short_audio_stays_an_identity_without_a_broken_graph() -> None:
    """A degenerate duration cannot yield a one-input concat graph."""
    draw, plan = draw_time_warp(_params(), random.Random(5), duration=1e-9)
    assert draw.applied is True
    assert plan is None


def test_long_audio_caps_the_number_of_graph_branches() -> None:
    """A long source keeps the labeled graph bounded and still swaps pairs."""
    draw, plan = draw_time_warp(_params(), random.Random(13), duration=600.0)
    assert draw.applied is True
    assert plan is not None
    assert len(plan.segments) <= 48
    assert plan.swaps >= 1


def test_order_swaps_at_least_one_pair() -> None:
    """A positive strength never degenerates into a passthrough graph."""
    draw, plan = draw_time_warp(_params(), random.Random(11), duration=4.0)
    assert draw.applied is True
    assert plan is not None
    assert plan.swaps >= 1
    starts = [segment[0] for segment in plan.segments]
    assert starts != sorted(starts)
    assert time_warp_graph(plan).count("atrim=") == len(plan.segments)


def test_silent_source_is_an_explicit_no_audio_skip() -> None:
    """A source without audio records ``no_audio`` instead of a graph."""
    plan = plan_audio_time_warp(context(has_audio=False), _params())
    entry = plan.applied_effects[0]
    assert (entry.applied, entry.reason, plan.filter_complex) == (False, "no_audio", None)


def test_applied_entry_matches_the_manifest_contract() -> None:
    """The manifest carries rounded parameters and no asset fields."""
    params = _params(
        audio_time_warp_strength_min=0.42,
        audio_time_warp_strength_max=0.42,
    )
    entry = plan_audio_time_warp(context(seed=9), params).applied_effects[0]
    assert entry.name == EFFECT_NAME
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["strength"] == round(entry.params["strength"], 6)
    assert entry.params["strength"] == 0.42
    assert not any(token in key for key in entry.params for token in ("asset", "replace", "dir"))


def test_registry_grows_to_sixty_eight_without_touching_existing_effects() -> None:
    """The registry keeps every existing effect and adds exactly the new one."""
    definition = EFFECT_REGISTRY[EFFECT_NAME]
    assert len(EFFECT_REGISTRY) == 68
    assert definition.params_model is AudioTimeWarpParams
    assert definition.group is None
    assert "audio_replace" in EFFECT_REGISTRY
    assert "audio_spectral_poison" in EFFECT_REGISTRY
    assert EFFECT_REGISTRY["audio_pitch"].group == "audio"


def test_seed_offset_is_unique_and_the_effect_is_not_a_prepass() -> None:
    """The effect owns one namespace and never declares a pre-pass."""
    offset = SEED_OFFSETS[EFFECT_NAME]
    assert list(SEED_OFFSETS.values()).count(offset) == 1
    plan = plan_audio_time_warp(context(seed=7), _params())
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
    """A profile may put the one DCT pre-pass first and the warp after it."""
    profile = build_profile(
        "test/time-warp-dct",
        (
            ProfileEffect(
                name="dct_perturb",
                params={
                    "dct_perturb_channel_skip_min": 0.0,
                    "dct_perturb_channel_skip_max": 0.0,
                },
            ),
            ProfileEffect(name=EFFECT_NAME, params=_strength_params(0.8)),
        ),
    )
    plan = plan_profile(_media(), profile, 42, "7.0.2")
    graph = compose_filter(plan.plans, has_audio=True)

    assert plan.prepass_dct is not None
    assert plan.prepass_filter_complex is None
    assert plan.prepass_audio is None
    assert [entry.name for entry in plan.effects] == ["dct_perturb", EFFECT_NAME]
    assert all(entry.applied for entry in plan.effects)
    assert "asplit=" in graph and "concat=n=" in graph
    assert graph.endswith("[aout]")


def _strength_params(value: float) -> dict[str, float]:
    """Return forced time-warp parameters for composition tests."""
    return {
        "audio_time_warp_probability_min": 1.0,
        "audio_time_warp_probability_max": 1.0,
        "audio_time_warp_strength_min": value,
        "audio_time_warp_strength_max": value,
    }


@pytest.mark.parametrize("strength", [0.0, 0.25, 0.5, 1.0])
def test_strength_stays_inside_the_schema(strength: float) -> None:
    """Every accepted strength resolves to the same value in the manifest."""
    params = _params(
        audio_time_warp_strength_min=strength,
        audio_time_warp_strength_max=strength,
    )
    entry = plan_audio_time_warp(context(seed=7), params).applied_effects[0]
    assert entry.params["strength"] == strength
