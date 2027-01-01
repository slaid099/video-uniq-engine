"""Unit tests for the clean ``audio_stereo_expand`` effect."""

from __future__ import annotations

import random
from dataclasses import replace
from pathlib import Path

import pytest
from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects.audio import AUDIO_EFFECT_MODELS, AUDIO_EFFECT_NAMES
from video_uniq_engine.effects.audio_stereo_expand import (
    EFFECT_NAME,
    draw_stereo_expand,
    plan_audio_stereo_expand,
    stereo_expand_graph,
)
from video_uniq_engine.effects.params import SEED_OFFSETS
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.schemas.effect.audio_params import AudioStereoExpandParams
from video_uniq_engine.schemas.media.models import MediaInfo


def _params(**overrides: object) -> AudioStereoExpandParams:
    """Build params with both gates wide open."""
    values: dict[str, object] = {
        "audio_stereo_expand_probability_min": 1.0,
        "audio_stereo_expand_probability_max": 1.0,
        "audio_stereo_expand_channel_skip_min": 0.0,
        "audio_stereo_expand_channel_skip_max": 0.0,
    }
    values.update(overrides)
    return AudioStereoExpandParams.model_validate(values)


def _exact(width: float, mix: float = 0.5) -> AudioStereoExpandParams:
    """Return one exact width/mix ladder value."""
    return _params(
        audio_stereo_expand_width_min=width,
        audio_stereo_expand_width_max=width,
        audio_stereo_expand_mix_min=mix,
        audio_stereo_expand_mix_max=mix,
    )


def _graph(seed: int, params: AudioStereoExpandParams) -> str | None:
    """Plan one render and return its audio graph."""
    return plan_audio_stereo_expand(context(seed=seed), params).filter_complex


def test_probability_is_only_a_gate() -> None:
    """Zero probability skips, one always applies and equality skips."""
    skipped, plan = draw_stereo_expand(
        _params(
            audio_stereo_expand_probability_min=0.0,
            audio_stereo_expand_probability_max=0.0,
        ),
        random.Random(1),
    )
    assert skipped.applied is False
    assert skipped.reason == "probability_skip"
    assert plan is None

    applied, plan = draw_stereo_expand(_params(), random.Random(1))
    assert applied.applied is True
    assert applied.reason is None
    assert plan is not None
    assert applied.resolved["width"] == 0.3

    equality_rng = random.Random(2)
    equality_rng.random = lambda: 0.5  # type: ignore[method-assign]
    equality, plan = draw_stereo_expand(
        _params(
            audio_stereo_expand_probability_min=0.5,
            audio_stereo_expand_probability_max=0.5,
        ),
        equality_rng,
    )
    assert equality.reason == "probability_skip"
    assert plan is None


def test_probability_value_never_scales_the_width() -> None:
    """A wider probability range changes only the gate, not drawn values."""
    narrow = _graph(7, _exact(0.4))
    wide = _graph(
        7,
        _params(
            audio_stereo_expand_width_min=0.4,
            audio_stereo_expand_width_max=0.4,
            audio_stereo_expand_mix_min=0.5,
            audio_stereo_expand_mix_max=0.5,
            audio_stereo_expand_probability_min=0.9,
            audio_stereo_expand_probability_max=1.0,
        ),
    )
    assert narrow is not None
    assert narrow == wide


def test_channel_skip_and_disabled_are_explicit_skips() -> None:
    """The optional channel gate and enabled flag keep the default-on contract."""
    channel_skip, plan = draw_stereo_expand(
        _params(
            audio_stereo_expand_channel_skip_min=1.0,
            audio_stereo_expand_channel_skip_max=1.0,
        ),
        random.Random(3),
    )
    assert (channel_skip.applied, channel_skip.reason, plan) == (False, "channel_skip", None)

    disabled, plan = draw_stereo_expand(
        _params(audio_stereo_expand_enabled=False),
        random.Random(3),
    )
    assert (disabled.applied, disabled.reason, plan) == (False, "disabled_by_default", None)


def test_zero_width_is_an_exact_identity() -> None:
    """A zero width emits no filter graph at all, so the audio is the source."""
    plan = plan_audio_stereo_expand(context(seed=7), _exact(0.0, mix=0.4))
    entry = plan.applied_effects[0]
    assert plan.filter_complex is None
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["width"] == 0.0


def test_mono_source_is_an_explicit_no_op_skip() -> None:
    """A mono source records ``mono_source`` instead of a graph or a failure."""
    plan = plan_audio_stereo_expand(
        context(seed=7, channels=1, layout="mono"),
        _exact(0.6),
    )
    entry = plan.applied_effects[0]
    assert (entry.applied, entry.reason, plan.filter_complex) == (False, "mono_source", None)
    assert plan.qc_profile.expected_audio_streams == 1


def test_same_seed_replays_and_another_seed_differs() -> None:
    """Seed determinism fixes the drawn values while another seed changes them."""
    params = _params(
        audio_stereo_expand_width_min=0.0,
        audio_stereo_expand_width_max=0.6,
        audio_stereo_expand_mix_min=0.1,
        audio_stereo_expand_mix_max=0.5,
    )
    first = _graph(7, params)
    second = _graph(7, params)
    other = _graph(8, params)

    assert first == second
    assert first != other


def test_graph_keeps_the_dry_track_and_adds_no_noise() -> None:
    """The graph crossfades the dry track with a clean mid/side widening."""
    plan = plan_audio_stereo_expand(context(seed=7, duration=5.0), _exact(0.6, mix=0.5))
    graph = plan.filter_complex
    assert graph is not None
    assert graph.startswith("[vin]null[vout];")
    assert "asplit=2[aexpwet][aexpdry]" in graph
    assert "pan=stereo|c0=1.300000*c0-0.300000*c1|c1=1.300000*c1-0.300000*c0" in graph
    assert "amix=inputs=2:duration=first" in graph
    assert "normalize=0" in graph
    assert "alimiter=" in graph
    assert "atrim=duration=5.000000" in graph
    assert graph.endswith("[aout]")
    for token in (
        "anoisesrc",
        "audio_noise",
        "audio_replace",
        "audio_stereo_swap",
        "extrastereo",
        "channelmap",
    ):
        assert token not in graph


def test_pan_coefficients_preserve_the_mono_fold_down() -> None:
    """Both pan rows sum to one, so the mono sum is the source sum exactly."""
    for width in (0.1, 0.3, 0.6):
        _, expand = draw_stereo_expand(_exact(width), random.Random(5))
        assert expand is not None
        graph = stereo_expand_graph(
            expand,
            duration=1.0,
            sample_rate=44100,
            layout="stereo",
        )
        direct = 1.0 + width / 2.0
        cross = width / 2.0
        assert f"c0={direct:.6f}*c0-{cross:.6f}*c1" in graph
        assert f"c1={direct:.6f}*c1-{cross:.6f}*c0" in graph
        # mid + side and mid - side both fold to the mid term only.
        assert pytest.approx(direct - cross) == 1.0


def test_applied_entry_matches_the_manifest_contract() -> None:
    """The manifest carries rounded parameters and no asset fields."""
    entry = plan_audio_stereo_expand(
        context(seed=9),
        _params(
            audio_stereo_expand_width_min=0.41234567,
            audio_stereo_expand_width_max=0.41234567,
            audio_stereo_expand_mix_min=0.31234567,
            audio_stereo_expand_mix_max=0.31234567,
        ),
    ).applied_effects[0]
    assert entry.name == EFFECT_NAME
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["audio"] == "modify"
    for key in ("width", "mix"):
        assert entry.params[key] == round(entry.params[key], 6)
    assert entry.params["width"] == 0.412346
    assert entry.params["mix"] == 0.312346
    assert not any(token in key for key in entry.params for token in ("asset", "replace", "dir"))


def test_silent_source_is_an_explicit_no_audio_skip() -> None:
    """A source without audio records ``no_audio`` instead of a graph."""
    plan = plan_audio_stereo_expand(context(has_audio=False), _params())
    entry = plan.applied_effects[0]
    assert (entry.applied, entry.reason, plan.filter_complex) == (False, "no_audio", None)


def test_graph_keeps_layout_and_duration() -> None:
    """A stereo source keeps its layout and the exact duration in the graph."""
    plan = plan_audio_stereo_expand(
        context(seed=7, sample_rate=32000, duration=2.5),
        _exact(0.4, mix=0.3),
    )
    graph = plan.filter_complex
    assert graph is not None
    assert "sample_rates=32000" in graph
    assert "channel_layouts=stereo" in graph
    assert "atrim=duration=2.500000" in graph
    profile = plan.qc_profile
    assert profile.expected_audio_channels == 2
    assert profile.expected_audio_channel_layout == "stereo"
    assert profile.expected_audio_sample_rate == 32000


def test_registry_grows_to_sixty_seven_without_touching_existing_effects() -> None:
    """The registry keeps every existing effect and adds exactly the new one."""
    definition = EFFECT_REGISTRY[EFFECT_NAME]
    assert len(EFFECT_REGISTRY) == 67
    assert len(AUDIO_EFFECT_NAMES) == 14
    assert definition.params_model is AudioStereoExpandParams
    assert definition.group is None
    assert EFFECT_NAME not in AUDIO_EFFECT_MODELS
    assert "audio_stereo_widen" in EFFECT_REGISTRY
    assert EFFECT_REGISTRY["audio_stereo_widen"].group == "audio"
    assert "audio_eq_tilt" in EFFECT_REGISTRY


def test_seed_offset_is_unique_and_the_effect_is_not_a_prepass() -> None:
    """The effect owns one namespace and never declares a pre-pass."""
    offset = SEED_OFFSETS[EFFECT_NAME]
    assert offset == 1580
    assert list(SEED_OFFSETS.values()).count(offset) == 1
    plan = plan_audio_stereo_expand(context(seed=7), _params())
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
    plan = plan_audio_stereo_expand(
        replace(
            context(seed=7),
            source=source,
            input_duration=5.2,
            input_audio_duration=5.2,
        ),
        _exact(0.4),
    )
    graph = plan.filter_complex
    assert graph is not None
    assert "sample_rates=32000" in graph
    assert plan.qc_profile.expected_audio_sample_rate == 32000
    assert plan.qc_profile.expected_audio_channel_layout == "stereo"
    assert pytest.approx(plan.expected_duration) == 5.2
