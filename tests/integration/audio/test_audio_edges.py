"""Integration tests for audio edge sources and unsupported streams."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.integration.audio.audio_helpers import (
    assert_audio_contract,
    assert_same_video,
    decode_pcm,
)
from tests.integration.render.wave_helpers import (
    qcheck,
    read_result,
    register_chain,
    register_effect,
    render,
)

from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration


def test_stereo_widen_skips_mono_without_upmixing(
    mono_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A mono source stays mono and records ``mono_source``."""
    active = register_effect(
        monkeypatch,
        "audio_stereo_widen",
        {"audio_stereo_widen_probability_min": 1.0, "audio_stereo_widen_probability_max": 1.0},
    )
    neutral = register_effect(
        monkeypatch,
        "audio_stereo_widen",
        {"audio_stereo_widen_probability_min": 0.0, "audio_stereo_widen_probability_max": 0.0},
        profile_id="test/audio-mono-neutral",
    )
    output = tmp_path / "mono.mp4"
    result = tmp_path / "mono.json"
    neutral_output = tmp_path / "mono-neutral.mp4"
    neutral_result = tmp_path / "mono-neutral.json"

    assert render(mono_source, output, result, active) == 0
    assert render(mono_source, neutral_output, neutral_result, neutral) == 0
    payload = read_result(result)

    assert_audio_contract(payload, mono_source, output, ffmpeg_path, rate=48000, channels=1)
    assert probe_media(output).audio_channel_layout == "mono"
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "mono_source"
    assert decode_pcm(ffmpeg_path, output) == decode_pcm(ffmpeg_path, neutral_output)
    assert_same_video(output, neutral_output, ffmpeg_path)


def test_noise_and_swap_upmix_a_mono_source_to_stereo(
    mono_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """The donor stereo guard lets noise and channelmap run on mono input."""
    profile = register_chain(
        monkeypatch,
        [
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
        ],
    )
    neutral = register_effect(
        monkeypatch,
        "audio_noise",
        {"audio_noise_probability_min": 0.0, "audio_noise_probability_max": 0.0},
        profile_id="test/audio-mono-neutral",
    )
    output = tmp_path / "mono-stereo.mp4"
    result = tmp_path / "mono-stereo.json"
    neutral_output = tmp_path / "mono-stereo-neutral.mp4"
    neutral_result = tmp_path / "mono-stereo-neutral.json"

    assert render(mono_source, output, result, profile) == 0
    assert render(mono_source, neutral_output, neutral_result, neutral) == 0
    payload = read_result(result)

    assert_audio_contract(
        payload,
        mono_source,
        output,
        ffmpeg_path,
        rate=48000,
        channels=2,
        layout="stereo",
    )
    assert all(effect["applied"] is True for effect in payload["effects"])
    assert decode_pcm(ffmpeg_path, output) != decode_pcm(ffmpeg_path, neutral_output)
    assert_same_video(output, neutral_output, ffmpeg_path)


def test_audio_effects_keep_the_source_sample_rate(
    rate44100_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A 44.1 kHz source stays at 44.1 kHz for noise and spectral poison."""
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
    output = tmp_path / "rate-44100.mp4"
    result = tmp_path / "rate-44100.json"

    assert render(rate44100_source, output, result, profile) == 0
    payload = read_result(result)

    assert_audio_contract(
        payload,
        rate44100_source,
        output,
        ffmpeg_path,
        rate=44100,
        channels=2,
        layout="stereo",
    )
    assert "sample_rate=44100" in payload["filter_complex"]
    assert "aresample=44100" in payload["filter_complex"]
    assert "highpass=f=18000" in payload["filter_complex"]


def test_silent_source_skips_audio_only_effects(
    silent_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """An audio-only effect on a silent source adds no empty stream."""
    profile = register_effect(
        monkeypatch,
        "audio_noise",
        {"audio_noise_probability_min": 1.0, "audio_noise_probability_max": 1.0},
    )
    output = tmp_path / "silent.mp4"
    result = tmp_path / "silent.json"

    assert render(silent_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert_audio_contract(payload, silent_source, output, ffmpeg_path, streams=0)
    assert rendered.audio_streams == 0
    assert qcheck(payload, "audio_stream")["status"] == "pass"
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "no_audio"
    assert rendered.duration == pytest.approx(probe_media(silent_source).duration, abs=0.15)


def test_audio_effect_survives_a_very_short_clip(
    short_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A 0.2-second clip still renders one correct audio stream."""
    profile = register_effect(
        monkeypatch,
        "audio_volume",
        {"audio_volume_min": 0.5, "audio_volume_max": 0.5},
    )
    output = tmp_path / "short.mp4"
    result = tmp_path / "short.json"

    assert render(short_source, output, result, profile) == 0
    payload = read_result(result)

    assert_audio_contract(payload, short_source, output, ffmpeg_path, rate=48000, channels=1)
    assert payload["duration_after"] == pytest.approx(0.2, abs=0.15)
    assert payload["effects"][0]["applied"] is True


def test_short_audio_stream_is_padded_to_the_video(
    short_audio_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Half a second of audio is padded to the two-second video timeline."""
    profile = register_effect(
        monkeypatch,
        "loudnorm",
        {
            "loudnorm_probability_min": 1.0,
            "loudnorm_probability_max": 1.0,
            "loudnorm_i_min": -16.0,
            "loudnorm_i_max": -16.0,
            "loudnorm_tp_min": -1.5,
            "loudnorm_tp_max": -1.5,
            "loudnorm_lra_min": 11.0,
            "loudnorm_lra_max": 11.0,
        },
    )
    output = tmp_path / "short-audio.mp4"
    result = tmp_path / "short-audio.json"

    assert render(short_audio_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert_audio_contract(
        payload,
        short_audio_source,
        output,
        ffmpeg_path,
        rate=48000,
        channels=1,
        layout="mono",
    )
    assert payload["expected_audio_duration"] == pytest.approx(2.0, abs=0.05)
    assert rendered.audio_duration == pytest.approx(2.0, abs=0.15)


def test_multiple_audio_streams_are_rejected_before_rendering(
    multi_audio_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The engine rejects a source with two audio streams and publishes nothing."""
    profile = register_effect(
        monkeypatch,
        "audio_volume",
        {"audio_volume_min": 1.0, "audio_volume_max": 1.0},
    )
    output = tmp_path / "multi.mp4"
    result = tmp_path / "multi.json"

    assert render(multi_audio_source, output, result, profile) == 1
    payload = read_result(result)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "unsupported_streams"
    assert not output.exists()
