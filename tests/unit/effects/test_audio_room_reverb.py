"""Unit tests for the clean ``audio_room_reverb`` effect."""

from __future__ import annotations

import random
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import pytest
from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects.audio import AUDIO_EFFECT_MODELS, AUDIO_EFFECT_NAMES
from video_uniq_engine.effects.audio_room_reverb import (
    EFFECT_NAME,
    draw_room_reverb,
    plan_audio_room_reverb,
    room_reverb_graph,
    tap_decays,
    tap_delays,
)
from video_uniq_engine.effects.params import SEED_OFFSETS
from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.schemas.effect.audio_params import AudioReverbParams, AudioRoomReverbParams
from video_uniq_engine.schemas.media.models import MediaInfo


def _params(**overrides: object) -> AudioRoomReverbParams:
    """Build params with both gates wide open."""
    values: dict[str, object] = {
        "audio_room_reverb_probability_min": 1.0,
        "audio_room_reverb_probability_max": 1.0,
        "audio_room_reverb_channel_skip_min": 0.0,
        "audio_room_reverb_channel_skip_max": 0.0,
    }
    values.update(overrides)
    return AudioRoomReverbParams.model_validate(values)


def _exact(
    decay: float,
    pre_delay_ms: float = 20.0,
    mix: float = 0.25,
) -> AudioRoomReverbParams:
    """Return one exact decay/pre-delay/mix ladder value."""
    return _params(
        audio_room_reverb_decay_min=decay,
        audio_room_reverb_decay_max=decay,
        audio_room_reverb_pre_delay_ms_min=pre_delay_ms,
        audio_room_reverb_pre_delay_ms_max=pre_delay_ms,
        audio_room_reverb_mix_min=mix,
        audio_room_reverb_mix_max=mix,
    )


def _graph(seed: int, params: AudioRoomReverbParams) -> str | None:
    """Plan one render and return its audio graph."""
    return plan_audio_room_reverb(context(seed=seed), params).filter_complex


def test_probability_is_only_a_gate() -> None:
    """Zero probability skips, one always applies and equality skips."""
    skipped, plan = draw_room_reverb(
        _params(
            audio_room_reverb_probability_min=0.0,
            audio_room_reverb_probability_max=0.0,
        ),
        random.Random(1),
    )
    assert skipped.applied is False
    assert skipped.reason == "probability_skip"
    assert plan is None

    applied, plan = draw_room_reverb(_params(), random.Random(1))
    assert applied.applied is True
    assert applied.reason is None
    assert plan is not None
    assert applied.resolved["decay"] == 0.3

    equality_rng = random.Random(2)
    equality_rng.random = lambda: 0.5  # type: ignore[method-assign]
    equality, plan = draw_room_reverb(
        _params(
            audio_room_reverb_probability_min=0.5,
            audio_room_reverb_probability_max=0.5,
        ),
        equality_rng,
    )
    assert equality.reason == "probability_skip"
    assert plan is None


def test_probability_value_never_scales_the_reverb() -> None:
    """A wider probability range changes only the gate, not drawn values."""
    narrow = _graph(7, _exact(0.4))
    wide = _graph(
        7,
        _params(
            audio_room_reverb_decay_min=0.4,
            audio_room_reverb_decay_max=0.4,
            audio_room_reverb_pre_delay_ms_min=20.0,
            audio_room_reverb_pre_delay_ms_max=20.0,
            audio_room_reverb_mix_min=0.25,
            audio_room_reverb_mix_max=0.25,
            audio_room_reverb_probability_min=0.9,
            audio_room_reverb_probability_max=1.0,
        ),
    )
    assert narrow is not None
    assert narrow == wide


def test_channel_skip_and_disabled_are_explicit_skips() -> None:
    """The optional channel gate and enabled flag keep the default-on contract."""
    channel_skip, plan = draw_room_reverb(
        _params(
            audio_room_reverb_channel_skip_min=1.0,
            audio_room_reverb_channel_skip_max=1.0,
        ),
        random.Random(3),
    )
    assert (channel_skip.applied, channel_skip.reason, plan) == (False, "channel_skip", None)

    disabled, plan = draw_room_reverb(
        _params(audio_room_reverb_enabled=False),
        random.Random(3),
    )
    assert (disabled.applied, disabled.reason, plan) == (False, "disabled_by_default", None)


def test_same_seed_replays_and_another_seed_differs() -> None:
    """Seed determinism fixes the drawn values while another seed changes them."""
    params = _params(
        audio_room_reverb_decay_min=0.1,
        audio_room_reverb_decay_max=0.6,
        audio_room_reverb_pre_delay_ms_min=5.0,
        audio_room_reverb_pre_delay_ms_max=60.0,
        audio_room_reverb_mix_min=0.1,
        audio_room_reverb_mix_max=0.4,
    )
    first = _graph(7, params)
    second = _graph(7, params)
    other = _graph(8, params)

    assert first == second
    assert first != other


def test_graph_keeps_the_dry_track_and_adds_no_noise() -> None:
    """The graph crossfades the dry track with a clean multi-tap room tail."""
    plan = plan_audio_room_reverb(context(seed=7, duration=5.0), _exact(0.5, 25.0, 0.35))
    graph = plan.filter_complex
    assert graph is not None
    assert graph.startswith("[vin]null[vout];")
    assert "asplit=2[arrvdry][arrvwet]" in graph
    assert "aecho=in_gain=0.0:out_gain=1.0:delays=" in graph
    assert "[arrvmix]" in graph and "volume=0.350000[arrvmix]" in graph
    assert "volume=1.000000[arrvorig]" in graph
    assert "amix=inputs=2:duration=first" in graph
    assert "normalize=0" in graph
    assert "alimiter=" in graph
    assert "atrim=duration=5.000000" in graph
    assert graph.endswith("[aout]")
    for token in (
        "anoisesrc",
        "audio_noise",
        "audio_replace",
        "afir",
        "convolution",
    ):
        assert token not in graph


def test_tap_ladder_grows_with_the_decay() -> None:
    """A longer decay spaces the reflections further and sustains them longer."""
    for decay in (0.1, 0.3, 0.6):
        delays = tap_delays(40.0, decay)
        decays = tap_decays(decay)
        assert len(delays) == len(decays) == 6
        assert delays[0] == 40.0
        assert list(delays) == sorted(delays)
        assert all(later < earlier for earlier, later in pairwise(decays))
        assert decays[0] == pytest.approx(0.7 * decay)
        assert all(gain < 0.45 for gain in decays)

    weak, strong = tap_delays(40.0, 0.1), tap_delays(40.0, 0.6)
    assert strong[-1] > weak[-1]
    assert sum(tap_decays(0.6)) > sum(tap_decays(0.1))


def test_pre_delay_shifts_every_reflection() -> None:
    """The first reflection lands at the pre-delay and the taps follow it."""
    early = tap_delays(5.0, 0.3)
    late = tap_delays(60.0, 0.3)
    assert early[0] == 5.0
    assert late[0] == 60.0
    assert [round(high - low, 6) for low, high in zip(early, late, strict=True)] == [55.0] * 6


def test_graph_keeps_layout_and_duration() -> None:
    """A stereo source keeps its layout and the exact duration in the graph."""
    _, room = draw_room_reverb(_exact(0.45, 30.0, 0.3), random.Random(5))
    assert room is not None
    graph = room_reverb_graph(room, duration=2.5, sample_rate=32000, layout="stereo")
    assert "sample_rates=32000" in graph
    assert "channel_layouts=stereo" in graph
    assert "atrim=duration=2.500000" in graph

    plan = plan_audio_room_reverb(
        context(seed=7, sample_rate=32000, duration=2.5),
        _exact(0.45, 30.0, 0.3),
    )
    profile = plan.qc_profile
    assert profile.expected_audio_channels == 2
    assert profile.expected_audio_channel_layout == "stereo"
    assert profile.expected_audio_sample_rate == 32000


def test_applied_entry_matches_the_manifest_contract() -> None:
    """The manifest carries rounded parameters and no asset fields."""
    entry = plan_audio_room_reverb(
        context(seed=9),
        _params(
            audio_room_reverb_decay_min=0.41234567,
            audio_room_reverb_decay_max=0.41234567,
            audio_room_reverb_pre_delay_ms_min=20.12345678,
            audio_room_reverb_pre_delay_ms_max=20.12345678,
            audio_room_reverb_mix_min=0.31234567,
            audio_room_reverb_mix_max=0.31234567,
        ),
    ).applied_effects[0]
    assert entry.name == EFFECT_NAME
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["audio"] == "modify"
    for key in ("decay", "pre_delay_ms", "mix"):
        assert entry.params[key] == round(entry.params[key], 6)
    assert entry.params["decay"] == 0.412346
    assert entry.params["pre_delay_ms"] == 20.123457
    assert entry.params["mix"] == 0.312346
    assert not any(token in key for key in entry.params for token in ("asset", "replace", "dir"))


def test_silent_source_is_an_explicit_no_audio_skip() -> None:
    """A source without audio records ``no_audio`` instead of a graph."""
    plan = plan_audio_room_reverb(context(has_audio=False), _params())
    entry = plan.applied_effects[0]
    assert (entry.applied, entry.reason, plan.filter_complex) == (False, "no_audio", None)


def test_registry_grows_to_sixty_eight_without_touching_existing_effects() -> None:
    """The registry keeps every existing effect and adds exactly the new one."""
    definition = EFFECT_REGISTRY[EFFECT_NAME]
    assert len(EFFECT_REGISTRY) == 68
    assert len(AUDIO_EFFECT_NAMES) == 14
    assert definition.params_model is AudioRoomReverbParams
    assert definition.group is None
    assert EFFECT_NAME not in AUDIO_EFFECT_MODELS
    assert "audio_reverb" in EFFECT_REGISTRY
    assert EFFECT_REGISTRY["audio_reverb"].group == "audio"
    assert EFFECT_REGISTRY["audio_reverb"].params_model is AudioReverbParams
    assert AudioReverbParams().audio_reverb_delay_min == 80
    assert AudioReverbParams().audio_reverb_decay_min == 0.05


def test_seed_offset_is_unique_and_the_effect_is_not_a_prepass() -> None:
    """The effect owns one namespace and never declares a pre-pass."""
    offset = SEED_OFFSETS[EFFECT_NAME]
    assert offset == 1590
    assert list(SEED_OFFSETS.values()).count(offset) == 1
    plan = plan_audio_room_reverb(context(seed=7), _params())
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
    plan = plan_audio_room_reverb(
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
