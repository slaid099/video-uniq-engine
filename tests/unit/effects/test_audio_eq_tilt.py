"""Unit tests for the clean ``audio_eq_tilt`` effect."""

from __future__ import annotations

import random
from dataclasses import replace
from pathlib import Path

import pytest
from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects.audio import AUDIO_EFFECT_MODELS, AUDIO_EFFECT_NAMES
from video_uniq_engine.effects.audio_eq_tilt import (
    EFFECT_NAME,
    draw_eq_tilt,
    eq_tilt_graph,
    plan_audio_eq_tilt,
)
from video_uniq_engine.effects.params import SEED_OFFSETS
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.schemas.effect.audio_params import AudioEqTiltParams
from video_uniq_engine.schemas.media.models import MediaInfo


def _params(**overrides: object) -> AudioEqTiltParams:
    """Build params with both gates wide open."""
    values: dict[str, object] = {
        "audio_eq_tilt_probability_min": 1.0,
        "audio_eq_tilt_probability_max": 1.0,
        "audio_eq_tilt_channel_skip_min": 0.0,
        "audio_eq_tilt_channel_skip_max": 0.0,
    }
    values.update(overrides)
    return AudioEqTiltParams.model_validate(values)


def _exact(tilt_db: float, pivot_hz: float = 1000.0, mix: float = 1.0) -> AudioEqTiltParams:
    """Return one exact tilt ladder value with a fixed pivot and mix."""
    return _params(
        audio_eq_tilt_tilt_db_min=tilt_db,
        audio_eq_tilt_tilt_db_max=tilt_db,
        audio_eq_tilt_pivot_hz_min=pivot_hz,
        audio_eq_tilt_pivot_hz_max=pivot_hz,
        audio_eq_tilt_mix_min=mix,
        audio_eq_tilt_mix_max=mix,
    )


def _graph(seed: int, params: AudioEqTiltParams) -> str | None:
    """Plan one render and return its audio graph."""
    return plan_audio_eq_tilt(context(seed=seed), params).filter_complex


def test_probability_is_only_a_gate() -> None:
    """Zero probability skips, one always applies and equality skips."""
    skipped, plan = draw_eq_tilt(
        _params(audio_eq_tilt_probability_min=0.0, audio_eq_tilt_probability_max=0.0),
        random.Random(1),
    )
    assert skipped.applied is False
    assert skipped.reason == "probability_skip"
    assert plan is None

    applied, plan = draw_eq_tilt(_params(), random.Random(1))
    assert applied.applied is True
    assert applied.reason is None
    assert plan is not None
    assert applied.resolved["tilt_db"] == 0.0

    equality_rng = random.Random(2)
    equality_rng.random = lambda: 0.5  # type: ignore[method-assign]
    equality, plan = draw_eq_tilt(
        _params(audio_eq_tilt_probability_min=0.5, audio_eq_tilt_probability_max=0.5),
        equality_rng,
    )
    assert equality.reason == "probability_skip"
    assert plan is None


def test_probability_value_never_scales_the_tilt() -> None:
    """A wider probability range changes only the gate, not drawn values."""
    narrow = _graph(7, _exact(3.0))
    wide = _graph(
        7,
        _params(
            audio_eq_tilt_tilt_db_min=3.0,
            audio_eq_tilt_tilt_db_max=3.0,
            audio_eq_tilt_probability_min=0.5,
            audio_eq_tilt_probability_max=1.0,
        ),
    )
    assert narrow is not None
    assert narrow == wide


def test_channel_skip_and_disabled_are_explicit_skips() -> None:
    """The optional channel gate and enabled flag keep the default-on contract."""
    channel_skip, plan = draw_eq_tilt(
        _params(
            audio_eq_tilt_channel_skip_min=1.0,
            audio_eq_tilt_channel_skip_max=1.0,
        ),
        random.Random(3),
    )
    assert (channel_skip.applied, channel_skip.reason, plan) == (False, "channel_skip", None)

    disabled, plan = draw_eq_tilt(
        _params(audio_eq_tilt_enabled=False),
        random.Random(3),
    )
    assert (disabled.applied, disabled.reason, plan) == (False, "disabled_by_default", None)


def test_tilt_and_mix_change_the_graph_within_the_natural_window() -> None:
    """Each ladder value changes the shelf gains and stays inside the schema."""
    graphs = {}
    for tilt_db, mix in ((-3.0, 0.3), (3.0, 0.6), (6.0, 1.0)):
        plan = plan_audio_eq_tilt(context(seed=7), _exact(tilt_db, mix=mix))
        graph = plan.filter_complex
        assert graph is not None
        assert f"volume={mix:.6f}[aeqmix]" in graph
        assert f"volume={1.0 - mix:.6f}[aeqorig]" in graph
        graphs[(tilt_db, mix)] = graph
    assert len(set(graphs.values())) == 3


def test_positive_tilt_brightens_and_negative_tilt_warms() -> None:
    """Positive tilt cuts lows and boosts highs; negative tilt swaps them."""
    bright = plan_audio_eq_tilt(context(seed=7), _exact(4.0)).filter_complex
    warm = plan_audio_eq_tilt(context(seed=7), _exact(-4.0)).filter_complex
    assert bright is not None and warm is not None
    assert "lowshelf=frequency=1000.000000:gain=-2.000000" in bright
    assert "highshelf=frequency=1000.000000:gain=2.000000" in bright
    assert "lowshelf=frequency=1000.000000:gain=2.000000" in warm
    assert "highshelf=frequency=1000.000000:gain=-2.000000" in warm


def test_zero_tilt_is_an_exact_identity() -> None:
    """A zero tilt emits no filter graph at all, so the audio is the source."""
    plan = plan_audio_eq_tilt(context(seed=7), _exact(0.0, mix=0.4))
    entry = plan.applied_effects[0]
    assert plan.filter_complex is None
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["tilt_db"] == 0.0


def test_same_seed_replays_and_another_seed_differs() -> None:
    """Seed determinism fixes the drawn values while another seed changes them."""
    params = _params(
        audio_eq_tilt_tilt_db_min=-6.0,
        audio_eq_tilt_tilt_db_max=6.0,
        audio_eq_tilt_pivot_hz_min=200.0,
        audio_eq_tilt_pivot_hz_max=4000.0,
        audio_eq_tilt_mix_min=0.1,
        audio_eq_tilt_mix_max=1.0,
    )
    first = _graph(7, params)
    second = _graph(7, params)
    other = _graph(8, params)

    assert first == second
    assert first != other


def test_graph_keeps_the_dry_track_and_adds_no_noise() -> None:
    """The graph crossfades the dry track with a clean shelf branch."""
    plan = plan_audio_eq_tilt(context(seed=7, duration=5.0), _exact(3.0, mix=0.6))
    graph = plan.filter_complex
    assert graph is not None
    assert graph.startswith("[vin]null[vout];")
    assert "lowshelf=" in graph and "highshelf=" in graph
    assert "asplit=2[aeqwet][aeqdry]" in graph
    assert "amix=inputs=2:duration=first" in graph
    assert "normalize=0" in graph
    assert "alimiter=" in graph
    assert "atrim=duration=5.000000" in graph
    assert graph.endswith("[aout]")
    for token in ("anoisesrc", "audio_noise", "audio_replace", "extrastereo"):
        assert token not in graph


def test_applied_entry_matches_the_manifest_contract() -> None:
    """The manifest carries rounded parameters and no asset fields."""
    entry = plan_audio_eq_tilt(
        context(seed=9),
        _params(
            audio_eq_tilt_tilt_db_min=2.1234567,
            audio_eq_tilt_tilt_db_max=2.1234567,
            audio_eq_tilt_pivot_hz_min=1234.5678901,
            audio_eq_tilt_pivot_hz_max=1234.5678901,
            audio_eq_tilt_mix_min=0.41234567,
            audio_eq_tilt_mix_max=0.41234567,
        ),
    ).applied_effects[0]
    assert entry.name == EFFECT_NAME
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["audio"] == "modify"
    for key in ("tilt_db", "pivot_hz", "mix"):
        assert entry.params[key] == round(entry.params[key], 6)
    assert entry.params["tilt_db"] == 2.123457
    assert entry.params["pivot_hz"] == 1234.56789
    assert entry.params["mix"] == 0.412346
    assert not any(token in key for key in entry.params for token in ("asset", "replace", "dir"))


def test_silent_source_is_an_explicit_no_audio_skip() -> None:
    """A source without audio records ``no_audio`` instead of a graph."""
    plan = plan_audio_eq_tilt(context(has_audio=False), _params())
    entry = plan.applied_effects[0]
    assert (entry.applied, entry.reason, plan.filter_complex) == (False, "no_audio", None)


def test_graph_keeps_layout_and_duration_for_mono() -> None:
    """A mono source keeps its layout and the exact duration in the graph."""
    plan = plan_audio_eq_tilt(
        context(seed=7, channels=1, layout="mono", duration=2.5),
        _exact(3.0),
    )
    graph = plan.filter_complex
    assert graph is not None
    assert "channel_layouts=mono" in graph
    assert "atrim=duration=2.500000" in graph
    profile = plan.qc_profile
    assert profile.expected_audio_channels == 1
    assert profile.expected_audio_channel_layout == "mono"


def test_tilt_graph_is_stable_for_a_fixed_plan() -> None:
    """The standalone graph helper renders the same labels and tail."""
    _, tilt = draw_eq_tilt(_params(), random.Random(5))
    assert tilt is not None
    graph = eq_tilt_graph(tilt, duration=1.5, sample_rate=44100, layout="stereo")
    assert graph.count("[aeqmix]") == 2
    assert "channel_layouts=stereo" in graph
    assert "aformat=sample_rates=44100:channel_layouts=stereo[aout]" in graph


def test_registry_grows_to_sixty_six_without_touching_existing_effects() -> None:
    """The registry keeps every existing effect and adds exactly the new one."""
    definition = EFFECT_REGISTRY[EFFECT_NAME]
    assert len(EFFECT_REGISTRY) == 66
    assert len(AUDIO_EFFECT_NAMES) == 14
    assert definition.params_model is AudioEqTiltParams
    assert definition.group is None
    assert EFFECT_NAME not in AUDIO_EFFECT_MODELS
    assert "audio_compression" in EFFECT_REGISTRY
    assert EFFECT_REGISTRY["audio_pitch"].group == "audio"


def test_seed_offset_is_unique_and_the_effect_is_not_a_prepass() -> None:
    """The effect owns one namespace and never declares a pre-pass."""
    offset = SEED_OFFSETS[EFFECT_NAME]
    assert offset == 1570
    assert list(SEED_OFFSETS.values()).count(offset) == 1
    plan = plan_audio_eq_tilt(context(seed=7), _params())
    assert plan.prepass_filter_complex is None
    assert plan.prepass_dct is None
    assert plan.prepass_audio is None
    assert plan.provides_audio is False


def test_media_context_keeps_the_source_properties() -> None:
    """Planning reads the source rate and layout without converting the track."""
    source = MediaInfo(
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
        audio_sample_rate=32000,
        audio_channels=2,
        audio_channel_layout="stereo",
    )
    plan = plan_audio_eq_tilt(
        replace(
            context(seed=7),
            source=source,
            input_duration=5.2,
            input_audio_duration=5.2,
        ),
        _exact(3.0),
    )
    graph = plan.filter_complex
    assert graph is not None
    assert "sample_rates=32000" in graph
    assert plan.qc_profile.expected_audio_sample_rate == 32000
    assert plan.qc_profile.expected_audio_channel_layout == "stereo"
    assert pytest.approx(plan.expected_duration) == 5.2
