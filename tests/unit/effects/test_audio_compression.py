"""Unit tests for the clean ``audio_compression`` effect."""

from __future__ import annotations

import random
from pathlib import Path

from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects import compose_filter
from video_uniq_engine.effects.audio import AUDIO_EFFECT_MODELS, AUDIO_EFFECT_NAMES
from video_uniq_engine.effects.audio_compression import (
    EFFECT_NAME,
    draw_compression,
    plan_audio_compression,
)
from video_uniq_engine.effects.params import SEED_OFFSETS
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import build_profile
from video_uniq_engine.schemas.effect.audio_params import AudioCompressionParams
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo


def _params(**overrides: object) -> AudioCompressionParams:
    """Build params with both gates wide open."""
    values: dict[str, object] = {
        "audio_compression_probability_min": 1.0,
        "audio_compression_probability_max": 1.0,
        "audio_compression_channel_skip_min": 0.0,
        "audio_compression_channel_skip_max": 0.0,
    }
    values.update(overrides)
    return AudioCompressionParams.model_validate(values)


def _exact(
    threshold_db: float,
    ratio: float,
    makeup_db: float,
    *,
    attack_ms: float = 10.0,
    release_ms: float = 120.0,
) -> AudioCompressionParams:
    """Return one exact ladder value with fixed attack and release."""
    return _params(
        audio_compression_threshold_db_min=threshold_db,
        audio_compression_threshold_db_max=threshold_db,
        audio_compression_ratio_min=ratio,
        audio_compression_ratio_max=ratio,
        audio_compression_attack_ms_min=attack_ms,
        audio_compression_attack_ms_max=attack_ms,
        audio_compression_release_ms_min=release_ms,
        audio_compression_release_ms_max=release_ms,
        audio_compression_makeup_db_min=makeup_db,
        audio_compression_makeup_db_max=makeup_db,
    )


def test_probability_is_only_a_gate() -> None:
    """Zero probability skips, one always applies and equality skips."""
    skipped, plan = draw_compression(
        _params(
            audio_compression_probability_min=0.0,
            audio_compression_probability_max=0.0,
        ),
        random.Random(1),
    )
    assert skipped.applied is False
    assert skipped.reason == "probability_skip"
    assert plan is None

    applied, plan = draw_compression(_params(), random.Random(1))
    assert applied.applied is True
    assert applied.reason is None
    assert plan is not None
    assert applied.resolved["ratio"] == 3.0

    equality_rng = random.Random(2)
    equality_rng.random = lambda: 0.5  # type: ignore[method-assign]
    equality, plan = draw_compression(
        _params(
            audio_compression_probability_min=0.5,
            audio_compression_probability_max=0.5,
        ),
        equality_rng,
    )
    assert equality.reason == "probability_skip"
    assert plan is None


def test_probability_value_never_scales_the_compression() -> None:
    """A wider probability range changes only the gate, not drawn values."""
    narrow = plan_audio_compression(context(seed=7), _params()).filter_complex
    wide = plan_audio_compression(
        context(seed=7),
        _params(
            audio_compression_probability_min=0.5,
            audio_compression_probability_max=1.0,
        ),
    ).filter_complex
    assert narrow == wide


def test_channel_skip_and_disabled_are_explicit_skips() -> None:
    """The optional channel gate and enabled flag keep the default-on contract."""
    channel_skip, plan = draw_compression(
        _params(
            audio_compression_channel_skip_min=1.0,
            audio_compression_channel_skip_max=1.0,
        ),
        random.Random(3),
    )
    assert (channel_skip.applied, channel_skip.reason, plan) == (False, "channel_skip", None)

    disabled, plan = draw_compression(
        _params(audio_compression_enabled=False),
        random.Random(3),
    )
    assert (disabled.applied, disabled.reason, plan) == (False, "disabled_by_default", None)


def test_threshold_ratio_and_makeup_change_the_graph_within_the_window() -> None:
    """Each ladder value changes the compressor branch and stays in schema."""
    graphs = {}
    for threshold_db, ratio, makeup_db in ((-14.0, 2.0, 0.5), (-18.0, 3.5, 2.0), (-24.0, 5.0, 4.0)):
        plan = plan_audio_compression(context(seed=7), _exact(threshold_db, ratio, makeup_db))
        graph = plan.filter_complex
        assert graph is not None
        assert f"threshold={threshold_db:.6f}dB" in graph
        assert f"ratio={ratio:.6f}" in graph
        assert f"makeup={10 ** (makeup_db / 20.0):.6f}" in graph
        graphs[(threshold_db, ratio, makeup_db)] = graph
    assert len(set(graphs.values())) == 3


def test_same_seed_replays_and_another_seed_differs() -> None:
    """Seed determinism fixes the drawn values while another seed changes them."""
    params = _params(
        audio_compression_threshold_db_min=-30.0,
        audio_compression_threshold_db_max=-5.0,
        audio_compression_ratio_min=1.5,
        audio_compression_ratio_max=6.0,
        audio_compression_attack_ms_min=5.0,
        audio_compression_attack_ms_max=50.0,
        audio_compression_release_ms_min=50.0,
        audio_compression_release_ms_max=400.0,
        audio_compression_makeup_db_min=0.0,
        audio_compression_makeup_db_max=6.0,
    )
    first = plan_audio_compression(context(seed=7), params).filter_complex
    second = plan_audio_compression(context(seed=7), params).filter_complex
    other = plan_audio_compression(context(seed=8), params).filter_complex

    assert first == second
    assert first != other


def test_graph_keeps_the_source_and_adds_clean_compression() -> None:
    """The graph compresses the full track and adds no noise or replacement."""
    plan = plan_audio_compression(context(seed=7, duration=5.0), _exact(-18.0, 3.5, 2.0))
    graph = plan.filter_complex
    assert graph is not None
    assert graph.startswith("[vin]null[vout];")
    assert "acompressor=threshold=-18.000000dB:ratio=3.500000:attack=10.000000" in graph
    assert "release=120.000000" in graph
    assert "alimiter=limit=0.950000:level=0" in graph
    assert "atrim=duration=5.000000" in graph
    assert graph.endswith("[aout]")
    assert "anoisesrc" not in graph
    assert "audio_noise" not in graph
    assert "audio_replace" not in graph


def test_applied_entry_matches_the_manifest_contract() -> None:
    """The manifest carries rounded parameters and no asset fields."""
    entry = plan_audio_compression(
        context(seed=9),
        _params(
            audio_compression_threshold_db_min=-18.1234567,
            audio_compression_threshold_db_max=-18.1234567,
            audio_compression_ratio_min=3.1234567,
            audio_compression_ratio_max=3.1234567,
            audio_compression_attack_ms_min=10.1234567,
            audio_compression_attack_ms_max=10.1234567,
            audio_compression_release_ms_min=120.1234567,
            audio_compression_release_ms_max=120.1234567,
            audio_compression_makeup_db_min=2.1234567,
            audio_compression_makeup_db_max=2.1234567,
        ),
    ).applied_effects[0]
    assert entry.name == EFFECT_NAME and entry.applied is True
    assert entry.reason is None
    assert entry.params["audio"] == "modify"
    for key in ("threshold_db", "ratio", "attack_ms", "release_ms", "makeup_db"):
        assert entry.params[key] == round(entry.params[key], 6)
    assert entry.params["ratio"] == 3.123457
    assert not any(token in key for key in entry.params for token in ("asset", "replace", "dir"))


def test_silent_source_is_an_explicit_no_audio_skip() -> None:
    """A source without audio records ``no_audio`` instead of a graph."""
    plan = plan_audio_compression(context(has_audio=False), _params())
    entry = plan.applied_effects[0]
    assert (entry.applied, entry.reason, plan.filter_complex) == (False, "no_audio", None)


def test_graph_keeps_layout_and_duration_for_mono() -> None:
    """A mono source keeps its layout and the exact duration in the graph."""
    plan = plan_audio_compression(
        context(seed=7, channels=1, layout="mono", duration=2.5),
        _exact(-18.0, 3.0, 1.0),
    )
    graph = plan.filter_complex
    assert graph is not None
    assert "channel_layouts=mono" in graph
    assert "atrim=duration=2.500000" in graph
    profile = plan.qc_profile
    assert profile.expected_audio_channels == 1
    assert profile.expected_audio_channel_layout == "mono"


def test_registry_grows_to_sixty_seven_without_touching_existing_effects() -> None:
    """The registry keeps every existing effect and adds exactly the new one."""
    definition = EFFECT_REGISTRY[EFFECT_NAME]
    assert len(EFFECT_REGISTRY) == 67
    assert len(AUDIO_EFFECT_NAMES) == 14
    assert definition.params_model is AudioCompressionParams
    assert definition.group is None
    assert EFFECT_NAME not in AUDIO_EFFECT_MODELS
    assert "audio_chorus" in EFFECT_REGISTRY
    assert "audio_flanger" in EFFECT_REGISTRY
    assert "audio_modulation" in EFFECT_REGISTRY
    assert EFFECT_REGISTRY["audio_pitch"].group == "audio"


def test_seed_offset_is_unique_and_the_effect_is_not_a_prepass() -> None:
    """The effect owns one namespace and never declares a pre-pass."""
    offset = SEED_OFFSETS[EFFECT_NAME]
    assert offset == 1560
    assert list(SEED_OFFSETS.values()).count(offset) == 1
    plan = plan_audio_compression(context(seed=7), _params())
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
    """A profile may put the one DCT pre-pass first and the compressor after it."""
    profile = build_profile(
        "test/compression-dct",
        (
            ProfileEffect(
                name="dct_perturb",
                params={
                    "dct_perturb_channel_skip_min": 0.0,
                    "dct_perturb_channel_skip_max": 0.0,
                },
            ),
            ProfileEffect(
                name=EFFECT_NAME,
                params=_exact(-18.0, 3.5, 2.0).model_dump(mode="json"),
            ),
        ),
    )
    plan = plan_profile(_media(), profile, 42, "7.0.2")
    graph = compose_filter(plan.plans, has_audio=True)

    assert plan.prepass_dct is not None
    assert plan.prepass_filter_complex is None
    assert plan.prepass_audio is None
    assert [entry.name for entry in plan.effects] == ["dct_perturb", EFFECT_NAME]
    assert all(entry.applied for entry in plan.effects)
    assert "acompressor=" in graph
    assert graph.endswith("[aout]")
