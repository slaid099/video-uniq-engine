"""Unit tests for the clean ``audio_flanger`` effect."""

from __future__ import annotations

import random
from pathlib import Path

from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects import compose_filter
from video_uniq_engine.effects.audio import AUDIO_EFFECT_MODELS, AUDIO_EFFECT_NAMES
from video_uniq_engine.effects.audio_flanger import (
    EFFECT_NAME,
    draw_flanger,
    flanger_graph,
    plan_audio_flanger,
)
from video_uniq_engine.effects.params import SEED_OFFSETS
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import build_profile
from video_uniq_engine.schemas.effect.audio_params import AudioFlangerParams
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo


def _params(**overrides: object) -> AudioFlangerParams:
    """Build params with both gates wide open."""
    values: dict[str, object] = {
        "audio_flanger_probability_min": 1.0,
        "audio_flanger_probability_max": 1.0,
        "audio_flanger_channel_skip_min": 0.0,
        "audio_flanger_channel_skip_max": 0.0,
    }
    values.update(overrides)
    return AudioFlangerParams.model_validate(values)


def _exact(depth: float, feedback: float, mix: float) -> AudioFlangerParams:
    """Return one exact ladder value with fixed rate and delay."""
    return _params(
        audio_flanger_depth_min=depth,
        audio_flanger_depth_max=depth,
        audio_flanger_rate_min=0.5,
        audio_flanger_rate_max=0.5,
        audio_flanger_delay_ms_min=3.0,
        audio_flanger_delay_ms_max=3.0,
        audio_flanger_feedback_min=feedback,
        audio_flanger_feedback_max=feedback,
        audio_flanger_mix_min=mix,
        audio_flanger_mix_max=mix,
    )


def _graph(seed: int, params: AudioFlangerParams) -> str | None:
    """Plan one render and return its audio graph."""
    return plan_audio_flanger(context(seed=seed), params).filter_complex


def test_probability_is_only_a_gate() -> None:
    """Zero probability skips, one always applies and equality skips."""
    skipped, plan = draw_flanger(
        _params(audio_flanger_probability_min=0.0, audio_flanger_probability_max=0.0),
        random.Random(1),
    )
    assert skipped.applied is False
    assert skipped.reason == "probability_skip"
    assert plan is None

    applied, plan = draw_flanger(_params(), random.Random(1))
    assert applied.applied is True
    assert applied.reason is None
    assert plan is not None
    assert applied.resolved["depth"] == 0.35

    equality_rng = random.Random(2)
    equality_rng.random = lambda: 0.5  # type: ignore[method-assign]
    equality, plan = draw_flanger(
        _params(audio_flanger_probability_min=0.5, audio_flanger_probability_max=0.5),
        equality_rng,
    )
    assert equality.reason == "probability_skip"
    assert plan is None


def test_probability_value_never_scales_the_flanger() -> None:
    """A wider probability range changes only the gate, not drawn values."""
    narrow = _graph(7, _params())
    wide = _graph(
        7,
        _params(
            audio_flanger_probability_min=0.5,
            audio_flanger_probability_max=1.0,
        ),
    )
    assert narrow == wide


def test_channel_skip_and_disabled_are_explicit_skips() -> None:
    """The optional channel gate and enabled flag keep the default-on contract."""
    channel_skip, plan = draw_flanger(
        _params(
            audio_flanger_channel_skip_min=1.0,
            audio_flanger_channel_skip_max=1.0,
        ),
        random.Random(3),
    )
    assert (channel_skip.applied, channel_skip.reason, plan) == (False, "channel_skip", None)

    disabled, plan = draw_flanger(
        _params(audio_flanger_enabled=False),
        random.Random(3),
    )
    assert (disabled.applied, disabled.reason, plan) == (False, "disabled_by_default", None)


def test_depth_feedback_and_mix_change_the_graph_within_the_natural_window() -> None:
    """Each ladder value changes the wet branch and stays inside the schema."""
    graphs = {}
    for depth, feedback, mix in ((0.2, 0.15, 0.15), (0.4, 0.3, 0.3), (0.6, 0.5, 0.45)):
        plan = plan_audio_flanger(context(seed=7), _exact(depth, feedback, mix))
        graph = plan.filter_complex
        assert graph is not None
        assert f"volume={mix:.6f}[afl_mix]" in graph
        assert f"depth={depth * 10.0:.6f}:" in graph
        assert f"regen={feedback * 100.0:.6f}:" in graph
        graphs[(depth, feedback, mix)] = graph
    assert len(set(graphs.values())) == 3


def test_same_seed_replays_and_another_seed_differs() -> None:
    """Seed determinism fixes the drawn values while another seed changes them."""
    params = _params(
        audio_flanger_depth_min=0.1,
        audio_flanger_depth_max=0.7,
        audio_flanger_rate_min=0.1,
        audio_flanger_rate_max=5.0,
        audio_flanger_delay_ms_min=1.0,
        audio_flanger_delay_ms_max=10.0,
        audio_flanger_feedback_min=0.0,
        audio_flanger_feedback_max=0.7,
        audio_flanger_mix_min=0.1,
        audio_flanger_mix_max=0.5,
    )
    first = _graph(7, params)
    second = _graph(7, params)
    other = _graph(8, params)

    assert first == second
    assert first != other


def test_graph_keeps_the_source_and_adds_a_clean_wet_copy() -> None:
    """The graph mixes the full dry track with a flanger branch and no noise."""
    plan = plan_audio_flanger(context(seed=7, duration=5.0), _exact(0.4, 0.3, 0.3))
    graph = plan.filter_complex
    assert graph is not None
    assert graph.startswith("[vin]null[vout];")
    assert "flanger=delay=3.000000:depth=4.000000:regen=30.000000:width=100.000000" in graph
    assert "speed=0.500000" in graph
    assert "asplit=2[afl_dry][afl_wet]" in graph
    assert "[afl_dry]volume=1.0[afl_orig]" in graph
    assert "amix=inputs=2:duration=first" in graph
    assert "normalize=0" in graph
    assert "atrim=duration=5.000000" in graph
    assert graph.endswith("[aout]")
    assert "anoisesrc" not in graph
    assert "audio_noise" not in graph
    assert "audio_replace" not in graph


def test_applied_entry_matches_the_manifest_contract() -> None:
    """The manifest carries rounded parameters and no asset fields."""
    entry = plan_audio_flanger(
        context(seed=9),
        _params(
            audio_flanger_depth_min=0.1234567,
            audio_flanger_depth_max=0.1234567,
            audio_flanger_rate_min=1.2345678,
            audio_flanger_rate_max=1.2345678,
            audio_flanger_delay_ms_min=3.1234567,
            audio_flanger_delay_ms_max=3.1234567,
            audio_flanger_feedback_min=0.3123456,
            audio_flanger_feedback_max=0.3123456,
            audio_flanger_mix_min=0.3123456,
            audio_flanger_mix_max=0.3123456,
        ),
    ).applied_effects[0]
    assert entry.name == EFFECT_NAME and entry.applied is True
    assert entry.reason is None
    assert entry.params["audio"] == "modify"
    for key in ("depth", "rate", "delay_ms", "feedback", "mix"):
        assert entry.params[key] == round(entry.params[key], 6)
    assert entry.params["delay_ms"] == 3.123457
    assert not any(token in key for key in entry.params for token in ("asset", "replace", "dir"))


def test_silent_source_is_an_explicit_no_audio_skip() -> None:
    """A source without audio records ``no_audio`` instead of a graph."""
    plan = plan_audio_flanger(context(has_audio=False), _params())
    entry = plan.applied_effects[0]
    assert (entry.applied, entry.reason, plan.filter_complex) == (False, "no_audio", None)


def test_graph_keeps_layout_and_duration_for_mono() -> None:
    """A mono source keeps its layout and the exact duration in the graph."""
    plan = plan_audio_flanger(
        context(seed=7, channels=1, layout="mono", duration=2.5),
        _exact(0.3, 0.2, 0.2),
    )
    graph = plan.filter_complex
    assert graph is not None
    assert "channel_layouts=mono" in graph
    assert "atrim=duration=2.500000" in graph
    profile = plan.qc_profile
    assert profile.expected_audio_channels == 1
    assert profile.expected_audio_channel_layout == "mono"


def test_flanger_graph_is_stable_for_a_fixed_plan() -> None:
    """The standalone graph helper renders the same labels and tail."""
    _, flanger = draw_flanger(_params(), random.Random(5))
    assert flanger is not None
    graph = flanger_graph(flanger, duration=1.5, sample_rate=44100, layout="stereo")
    assert graph.count("[afl_mod]") == 2
    assert "channel_layouts=stereo" in graph
    assert "aformat=sample_rates=44100:channel_layouts=stereo[aout]" in graph


def test_registry_grows_to_sixty_eight_without_touching_existing_effects() -> None:
    """The registry keeps every existing effect and adds exactly the new one."""
    definition = EFFECT_REGISTRY[EFFECT_NAME]
    assert len(EFFECT_REGISTRY) == 68
    assert len(AUDIO_EFFECT_NAMES) == 14
    assert definition.params_model is AudioFlangerParams
    assert definition.group is None
    assert EFFECT_NAME not in AUDIO_EFFECT_MODELS
    assert "audio_chorus" in EFFECT_REGISTRY
    assert "audio_modulation" in EFFECT_REGISTRY
    assert EFFECT_REGISTRY["audio_pitch"].group == "audio"


def test_seed_offset_is_unique_and_the_effect_is_not_a_prepass() -> None:
    """The effect owns one namespace and never declares a pre-pass."""
    offset = SEED_OFFSETS[EFFECT_NAME]
    assert offset == 1550
    assert list(SEED_OFFSETS.values()).count(offset) == 1
    plan = plan_audio_flanger(context(seed=7), _params())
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
    """A profile may put the one DCT pre-pass first and the flanger after it."""
    profile = build_profile(
        "test/flanger-dct",
        (
            ProfileEffect(
                name="dct_perturb",
                params={
                    "dct_perturb_channel_skip_min": 0.0,
                    "dct_perturb_channel_skip_max": 0.0,
                },
            ),
            ProfileEffect(name=EFFECT_NAME, params=_exact(0.4, 0.3, 0.3).model_dump(mode="json")),
        ),
    )
    plan = plan_profile(_media(), profile, 42, "7.0.2")
    graph = compose_filter(plan.plans, has_audio=True)

    assert plan.prepass_dct is not None
    assert plan.prepass_filter_complex is None
    assert plan.prepass_audio is None
    assert [entry.name for entry in plan.effects] == ["dct_perturb", EFFECT_NAME]
    assert all(entry.applied for entry in plan.effects)
    assert "flanger=" in graph and "amix=inputs=2" in graph
    assert graph.endswith("[aout]")
