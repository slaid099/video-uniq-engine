"""Integration tests for the deterministic external audio replacement."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.integration.audio.audio_helpers import (
    assert_audio_contract,
    assert_same_video,
    decode_pcm,
    video_timeline,
)
from tests.integration.render.wave_helpers import (
    read_result,
    register_chain,
    register_effect,
    render,
)

from video_uniq_engine.effects.config import ASSET_ROOTS_ENV
from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration


def _replace_params(directory: str = "audio", **overrides: object) -> dict[str, object]:
    """Return replacement parameters forced to apply."""
    values: dict[str, object] = {
        "audio_replace_dir": directory,
        "audio_replace_probability_min": 1.0,
        "audio_replace_probability_max": 1.0,
        "audio_replace_channel_skip_min": 0.0,
        "audio_replace_channel_skip_max": 0.0,
        "audio_replace_required": True,
    }
    values.update(overrides)
    return values


def _neutral_profile(monkeypatch: pytest.MonkeyPatch) -> object:
    """Register a duration-preserving profile with no audio processing."""
    return register_effect(
        monkeypatch,
        "audio_noise",
        {"audio_noise_probability_min": 0.0, "audio_noise_probability_max": 0.0},
        profile_id="test/audio-replace-neutral",
    )


def test_audio_replace_swaps_the_track_and_keeps_video(
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """The pre-pass loops an asset, keeps the video and normalizes the audio."""
    profile = register_effect(monkeypatch, "audio_replace", _replace_params())
    neutral = _neutral_profile(monkeypatch)
    output = tmp_path / "replace.mp4"
    result = tmp_path / "replace.json"
    neutral_output = tmp_path / "neutral.mp4"
    neutral_result = tmp_path / "neutral.json"

    assert render(stereo_source, output, result, profile) == 0
    assert render(stereo_source, neutral_output, neutral_result, neutral) == 0
    payload = read_result(result)
    entry = payload["effects"][0]

    assert_audio_contract(
        payload,
        stereo_source,
        output,
        ffmpeg_path,
        rate=48000,
        channels=2,
        layout="stereo",
    )
    assert entry["applied"] is True
    assert entry["params"]["asset_id"].startswith("audio/")
    assert len(entry["params"]["asset_sha256"]) == 64
    assert entry["params"]["output_sample_rate"] == 48000
    assert entry["params"]["output_channels"] == 2
    graph = entry["params"]["graph"]
    assert "-stream_loop -1 -map 0:v -map 1:a -c:v copy" in graph
    assert "aresample=osr=48000" in graph
    assert "-c:a pcm_s16le" in graph
    assert "-shortest" in graph
    assert decode_pcm(ffmpeg_path, output) != decode_pcm(ffmpeg_path, stereo_source)
    assert_same_video(output, neutral_output, ffmpeg_path)
    output_start, output_duration = video_timeline(ffmpeg_path, output)
    neutral_start, neutral_duration = video_timeline(ffmpeg_path, neutral_output)
    assert output_start == pytest.approx(neutral_start, abs=0.001)
    assert output_duration == pytest.approx(neutral_duration, abs=0.02)
    assert output_duration == pytest.approx(3.0, abs=0.01)
    assert probe_media(output).audio_duration == pytest.approx(3.0, abs=0.15)


@pytest.mark.parametrize(("directory", "asset_duration"), [("short", 0.5), ("long", 6.0)])
def test_audio_replace_loops_short_and_trims_long_assets(
    directory: str,
    asset_duration: float,
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Audio length follows the three-second video regardless of asset length."""
    profile = register_effect(
        monkeypatch,
        "audio_replace",
        _replace_params(directory),
        profile_id=f"test/audio-replace-{directory}",
    )
    output = tmp_path / f"replace-{directory}.mp4"
    result = tmp_path / f"replace-{directory}.json"

    assert render(stereo_source, output, result, profile) == 0
    payload = read_result(result)
    entry = payload["effects"][0]

    assert_audio_contract(payload, stereo_source, output, ffmpeg_path, rate=48000, channels=2)
    assert entry["applied"] is True
    assert entry["params"]["asset_duration"] == pytest.approx(asset_duration, abs=0.01)
    assert probe_media(output).audio_duration == pytest.approx(3.0, abs=0.15)


def test_audio_replace_on_silent_source_adds_one_stream(
    silent_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A silent source gains exactly one audio stream from the pre-pass."""
    profile = register_chain(
        monkeypatch,
        [
            ("audio_replace", _replace_params()),
            (
                "audio_noise",
                {"audio_noise_probability_min": 1.0, "audio_noise_probability_max": 1.0},
            ),
        ],
    )
    output = tmp_path / "silent-replace.mp4"
    result = tmp_path / "silent-replace.json"

    assert render(silent_source, output, result, profile) == 0
    payload = read_result(result)
    effects = payload["effects"]

    assert_audio_contract(
        payload,
        silent_source,
        output,
        ffmpeg_path,
        rate=48000,
        channels=2,
        layout="stereo",
    )
    assert [effect["name"] for effect in effects] == ["audio_replace", "audio_noise"]
    assert effects[0]["applied"] is True
    assert effects[1]["applied"] is False
    assert effects[1]["reason"] == "no_audio"
    assert payload["expected_audio_streams"] == 1
    assert any(decode_pcm(ffmpeg_path, output))


def test_audio_replace_probability_skip_keeps_the_source_audio(
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """skip=1 records the roll and leaves the source audio untouched."""
    profile = register_effect(
        monkeypatch,
        "audio_replace",
        _replace_params(audio_replace_required=False)
        | {"audio_replace_probability_min": 0.0, "audio_replace_probability_max": 0.0},
        profile_id="test/audio-replace-skip",
    )
    neutral = _neutral_profile(monkeypatch)
    output = tmp_path / "skip.mp4"
    result = tmp_path / "skip.json"
    neutral_output = tmp_path / "skip-neutral.mp4"
    neutral_result = tmp_path / "skip-neutral.json"

    assert render(stereo_source, output, result, profile) == 0
    assert render(stereo_source, neutral_output, neutral_result, neutral) == 0
    payload = read_result(result)
    entry = payload["effects"][0]

    assert entry["applied"] is False
    assert entry["reason"] == "probability_skip"
    assert 0.0 <= entry["params"]["roll"] < 1.0
    assert decode_pcm(ffmpeg_path, output) == decode_pcm(ffmpeg_path, neutral_output)
    assert_same_video(output, neutral_output, ffmpeg_path)


def test_audio_replace_channel_skip_keeps_the_source_audio(
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """skip=1 records the channel-skip draw and leaves the source untouched."""
    profile = register_effect(
        monkeypatch,
        "audio_replace",
        _replace_params(audio_replace_required=False)
        | {"audio_replace_channel_skip_min": 1.0, "audio_replace_channel_skip_max": 1.0},
        profile_id="test/audio-replace-channel-skip",
    )
    neutral = _neutral_profile(monkeypatch)
    output = tmp_path / "channel-skip.mp4"
    result = tmp_path / "channel-skip.json"
    neutral_output = tmp_path / "channel-skip-neutral.mp4"
    neutral_result = tmp_path / "channel-skip-neutral.json"

    assert render(stereo_source, output, result, profile) == 0
    assert render(stereo_source, neutral_output, neutral_result, neutral) == 0
    payload = read_result(result)
    entry = payload["effects"][0]

    assert entry["applied"] is False
    assert entry["reason"] == "channel_skip"
    assert entry["params"]["skip_threshold"] == 1.0
    assert 0.0 <= entry["params"]["skip_roll"] < 1.0
    assert decode_pcm(ffmpeg_path, output) == decode_pcm(ffmpeg_path, neutral_output)
    assert_same_video(output, neutral_output, ffmpeg_path)


def test_audio_replace_is_deterministic(
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Two identical requests pick the same asset and publish the same bytes."""
    profile = register_effect(monkeypatch, "audio_replace", _replace_params())
    first_output = tmp_path / "first.mp4"
    first_result = tmp_path / "first.json"
    second_output = tmp_path / "second.mp4"
    second_result = tmp_path / "second.json"

    assert render(stereo_source, first_output, first_result, profile) == 0
    assert render(stereo_source, second_output, second_result, profile) == 0
    first = read_result(first_result)
    second = read_result(second_result)

    assert first["effects"] == second["effects"]
    assert first["output_sha256"] == second["output_sha256"]
    assert decode_pcm(ffmpeg_path, first_output) == decode_pcm(ffmpeg_path, second_output)


def test_required_replace_without_a_pool_fails_before_rendering(
    stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A required replacement reports a preflight error and publishes nothing."""
    monkeypatch.delenv(ASSET_ROOTS_ENV)
    profile = register_effect(monkeypatch, "audio_replace", _replace_params())
    output = tmp_path / "missing.mp4"
    result = tmp_path / "missing.json"

    assert render(stereo_source, output, result, profile) == 1
    payload = read_result(result)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "audio_asset_missing"
    assert not output.exists()
