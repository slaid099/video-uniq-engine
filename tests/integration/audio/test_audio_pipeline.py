"""Integration tests for the audio wave: effect proof, order and replay."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.integration.audio.audio_cases import AUDIO_CASES
from tests.integration.audio.audio_helpers import (
    assert_audio_contract,
    assert_same_video,
    band_energy,
    decode_pcm,
    float_peak,
)
from tests.integration.render.wave_helpers import (
    qcheck,
    read_result,
    register_chain,
    register_effect,
    render,
)

pytestmark = pytest.mark.integration

CHAIN_EFFECTS: list[tuple[str, dict[str, Any]]] = [
    ("audio_pitch", {"audio_pitch_min": 0.95, "audio_pitch_max": 0.95}),
    ("audio_rate", {"audio_rate_min": 0.95, "audio_rate_max": 0.95}),
    ("audio_volume", {"audio_volume_min": 0.8, "audio_volume_max": 0.8}),
    (
        "audio_bass",
        {"audio_bass_probability_min": 1.0, "audio_bass_probability_max": 1.0},
    ),
    (
        "audio_midrange",
        {"audio_midrange_probability_min": 1.0, "audio_midrange_probability_max": 1.0},
    ),
    (
        "audio_treble",
        {"audio_treble_probability_min": 1.0, "audio_treble_probability_max": 1.0},
    ),
    (
        "audio_echo",
        {"audio_echo_probability_min": 1.0, "audio_echo_probability_max": 1.0},
    ),
    (
        "audio_reverb",
        {"audio_reverb_probability_min": 1.0, "audio_reverb_probability_max": 1.0},
    ),
    (
        "audio_noise",
        {"audio_noise_probability_min": 1.0, "audio_noise_probability_max": 1.0},
    ),
    (
        "audio_stereo_swap",
        {
            "audio_stereo_swap_enabled": True,
            "audio_stereo_swap_probability_min": 1.0,
            "audio_stereo_swap_probability_max": 1.0,
        },
    ),
    ("audio_phaser", {"audio_phaser_probability_min": 1.0, "audio_phaser_probability_max": 1.0}),
    (
        "audio_stereo_widen",
        {"audio_stereo_widen_probability_min": 1.0, "audio_stereo_widen_probability_max": 1.0},
    ),
    ("loudnorm", {"loudnorm_probability_min": 1.0, "loudnorm_probability_max": 1.0}),
    (
        "audio_spectral_poison",
        {
            "audio_spectral_poison_channel_skip_min": 0.0,
            "audio_spectral_poison_channel_skip_max": 0.0,
            "audio_spectral_poison_freq_min": 18000.0,
            "audio_spectral_poison_freq_max": 18000.0,
        },
    ),
]


@pytest.mark.parametrize(("name", "params", "neutral"), AUDIO_CASES)
def test_each_audio_effect_changes_audio_and_keeps_video(
    name: str,
    params: dict[str, Any],
    neutral: dict[str, Any],
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Every active effect changes PCM while both renders share video bytes."""
    active_profile = register_effect(monkeypatch, name, params)
    neutral_profile = register_effect(
        monkeypatch,
        name,
        neutral,
        profile_id=f"test/audio-{name}-neutral",
    )
    output = tmp_path / f"{name}.mp4"
    result = tmp_path / f"{name}.json"
    neutral_output = tmp_path / f"{name}-neutral.mp4"
    neutral_result = tmp_path / f"{name}-neutral.json"

    assert render(stereo_source, output, result, active_profile) == 0
    assert render(stereo_source, neutral_output, neutral_result, neutral_profile) == 0
    payload = read_result(result)
    neutral_payload = read_result(neutral_result)

    assert_audio_contract(payload, stereo_source, output, ffmpeg_path, rate=48000, channels=2)
    assert payload["effects"][0]["name"] == name
    assert payload["effects"][0]["applied"] is True
    assert payload["effects"][0]["reason"] is None
    assert_same_video(output, neutral_output, ffmpeg_path)
    assert decode_pcm(ffmpeg_path, output) != decode_pcm(ffmpeg_path, neutral_output)
    assert payload["output_sha256"] != neutral_payload["output_sha256"]


def test_audio_chain_merges_the_donor_graph_order(
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """All audio effects share one stage; echo wins the reverb mutex."""
    profile = register_chain(monkeypatch, CHAIN_EFFECTS)
    output = tmp_path / "chain.mp4"
    result = tmp_path / "chain.json"

    assert render(stereo_source, output, result, profile) == 0
    payload = read_result(result)
    assert_audio_contract(payload, stereo_source, output, ffmpeg_path, rate=48000, channels=2)

    effects = payload["effects"]
    assert [effect["name"] for effect in effects] == [name for name, _ in CHAIN_EFFECTS]
    reverb = next(effect for effect in effects if effect["name"] == "audio_reverb")
    assert reverb["applied"] is False
    assert reverb["reason"] == "mutex_echo"
    assert all(effect["applied"] for effect in effects if effect["name"] != "audio_reverb")

    graph = payload["filter_complex"]
    assert graph.count("aecho=") == 1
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


def test_noise_and_spectral_graph_is_reproducible(
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Seeded noise and spectral poison replay the graph and output bytes."""
    profile = register_chain(
        monkeypatch,
        [
            (
                "audio_noise",
                {
                    "audio_noise_probability_min": 1.0,
                    "audio_noise_probability_max": 1.0,
                    "audio_noise_level_min": 0.03,
                    "audio_noise_level_max": 0.03,
                },
            ),
            (
                "audio_spectral_poison",
                {
                    "audio_spectral_poison_channel_skip_min": 0.0,
                    "audio_spectral_poison_channel_skip_max": 0.0,
                    "audio_spectral_poison_freq_min": 18000.0,
                    "audio_spectral_poison_freq_max": 18000.0,
                },
            ),
        ],
    )
    first_output = tmp_path / "first.mp4"
    first_result = tmp_path / "first.json"
    second_output = tmp_path / "second.mp4"
    second_result = tmp_path / "second.json"
    other_output = tmp_path / "attempt-2.mp4"
    other_result = tmp_path / "attempt-2.json"

    assert render(stereo_source, first_output, first_result, profile, attempt=1) == 0
    assert render(stereo_source, second_output, second_result, profile, attempt=1) == 0
    assert render(stereo_source, other_output, other_result, profile, attempt=2) == 0
    first = read_result(first_result)
    second = read_result(second_result)
    other = read_result(other_result)

    assert "random(0)" not in first["filter_complex"]
    assert first["filter_complex"] == second["filter_complex"]
    assert first["effects"] == second["effects"]
    assert first["output_sha256"] == second["output_sha256"]
    assert decode_pcm(ffmpeg_path, first_output) == decode_pcm(ffmpeg_path, second_output)
    assert float_peak(ffmpeg_path, first_output) < 1.0
    assert first["filter_complex"] != other["filter_complex"]
    assert first["output_sha256"] != other["output_sha256"]


def test_spectral_poison_adds_energy_above_17_khz(
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """The seeded pink noise raises the near-Nyquist band measurably."""
    params = next(params for name, params, _ in AUDIO_CASES if name == "audio_spectral_poison")
    neutral = next(neutral for name, _, neutral in AUDIO_CASES if name == "audio_spectral_poison")
    profile = register_effect(monkeypatch, "audio_spectral_poison", params)
    neutral_profile = register_effect(
        monkeypatch,
        "audio_spectral_poison",
        neutral,
        profile_id="test/audio-spectral-neutral",
    )
    output = tmp_path / "spectral.mp4"
    result = tmp_path / "spectral.json"
    neutral_output = tmp_path / "spectral-neutral.mp4"
    neutral_result = tmp_path / "spectral-neutral.json"

    assert render(stereo_source, output, result, profile) == 0
    assert render(stereo_source, neutral_output, neutral_result, neutral_profile) == 0
    payload = read_result(result)
    active_energy = band_energy(ffmpeg_path, output, 17500.0, 18500.0)
    neutral_energy = band_energy(ffmpeg_path, neutral_output, 17500.0, 18500.0)

    assert qcheck(payload, "audio_level")["status"] == "pass"
    assert active_energy - neutral_energy > 6.0


def test_spectral_poison_applies_to_a_silent_audio_track(
    silent_audio_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A silent audio track still receives the seeded near-Nyquist mix."""
    params = next(params for name, params, _ in AUDIO_CASES if name == "audio_spectral_poison")
    neutral = next(neutral for name, _, neutral in AUDIO_CASES if name == "audio_spectral_poison")
    profile = register_effect(
        monkeypatch,
        "audio_spectral_poison",
        params,
        profile_id="test/audio-spectral-silence",
    )
    neutral_profile = register_effect(
        monkeypatch,
        "audio_spectral_poison",
        neutral,
        profile_id="test/audio-spectral-silence-neutral",
    )
    output = tmp_path / "silent-spectral.mp4"
    result = tmp_path / "silent-spectral.json"
    neutral_output = tmp_path / "silent-spectral-neutral.mp4"
    neutral_result = tmp_path / "silent-spectral-neutral.json"

    assert render(silent_audio_source, output, result, profile) == 0
    assert render(silent_audio_source, neutral_output, neutral_result, neutral_profile) == 0
    payload = read_result(result)
    neutral_payload = read_result(neutral_result)

    assert_audio_contract(
        payload,
        silent_audio_source,
        output,
        ffmpeg_path,
        rate=48000,
        channels=2,
        layout="stereo",
    )
    assert qcheck(payload, "audio_level")["status"] == "pass"
    assert qcheck(neutral_payload, "audio_level")["status"] == "pass"
    assert payload["effects"][0]["applied"] is True
    active_energy = band_energy(ffmpeg_path, output, 17500.0, 18500.0)
    neutral_energy = band_energy(ffmpeg_path, neutral_output, 17500.0, 18500.0)
    assert active_energy - neutral_energy > 6.0
