"""Integration contract for the audio_replace strength mix."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from tests.integration.audio.audio_helpers import (
    assert_audio_contract,
    assert_same_video,
    decode_pcm,
    float_peak,
)
from tests.integration.render.wave_helpers import (
    qcheck,
    read_result,
    register_effect,
    render,
)

from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration

_STRENGTHS = (("weak", 0.4), ("medium", 0.7), ("strong", 1.0))


def _portrait_source(ffmpeg: str, path: Path) -> Path:
    """Encode one second of 1080x1920 9:16 video with a stereo tone."""
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1080x1920:rate=30:duration=1",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc=0.5*sin(2*PI*440*t)|0.5*sin(2*PI*660*t):s=48000:d=1",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def _replace_params(strength: float) -> dict[str, object]:
    """Return the ladder configuration: always apply with explicit strength."""
    return {
        "audio_replace_dir": "audio",
        "audio_replace_probability_min": 1.0,
        "audio_replace_probability_max": 1.0,
        "audio_replace_channel_skip_min": 0.0,
        "audio_replace_channel_skip_max": 0.0,
        "audio_replace_strength_min": strength,
        "audio_replace_strength_max": strength,
        "audio_replace_required": True,
    }


def _neutral_profile(monkeypatch: pytest.MonkeyPatch) -> object:
    """Register a duration-preserving profile with no audio processing."""
    return register_effect(
        monkeypatch,
        "audio_noise",
        {"audio_noise_probability_min": 0.0, "audio_noise_probability_max": 0.0},
        profile_id="test/audio-replace-strength-neutral",
    )


def test_strength_changes_audio_and_keeps_the_video_contract(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Weak, medium and strong alter audio while 9:16 video stays untouched."""
    source = _portrait_source(ffmpeg_path, tmp_path / "source.mp4")
    neutral = _neutral_profile(monkeypatch)
    neutral_output = tmp_path / "neutral.mp4"
    neutral_result = tmp_path / "neutral.json"
    assert render(source, neutral_output, neutral_result, neutral, seed=1234) == 0

    source_info = probe_media(source)
    source_size = source.stat().st_size
    outputs: dict[str, Path] = {}
    payloads: dict[str, dict[str, object]] = {}
    for name, strength in _STRENGTHS:
        profile = register_effect(
            monkeypatch,
            "audio_replace",
            _replace_params(strength),
            profile_id=f"test/audio-replace-strength-{name}",
        )
        output = tmp_path / f"{name}.mp4"
        result = tmp_path / f"{name}.json"
        assert render(source, output, result, profile, seed=1234) == 0
        outputs[name] = output
        payloads[name] = read_result(result)

    for name, strength in _STRENGTHS:
        payload = payloads[name]
        output = outputs[name]
        rendered = probe_media(output)
        entry = payload["effects"][0]

        assert_audio_contract(
            payload,
            source,
            output,
            ffmpeg_path,
            rate=48000,
            channels=2,
            layout="stereo",
        )
        assert (rendered.width, rendered.height) == (1080, 1920)
        assert rendered.nominal_fps == pytest.approx(source_info.nominal_fps, rel=0.01)
        assert rendered.duration == pytest.approx(source_info.duration, abs=0.01)
        assert payload["duration_after"] == pytest.approx(payload["duration_before"], abs=0.15)
        assert qcheck(payload, "output_size")["status"] == "pass"
        assert output.stat().st_size < min(50_000_000, 2 * source_size)
        assert float_peak(ffmpeg_path, output) > 0.01
        assert_same_video(output, neutral_output, ffmpeg_path)

        assert entry["applied"] is True
        assert entry["reason"] is None
        assert entry["params"]["strength"] == strength
        assert entry["params"]["probability"] == 1.0
        assert entry["params"]["skip_threshold"] == 0.0
        graph = entry["params"]["graph"]
        assert "-c:v copy" in graph
        assert "-vf" not in graph
        if strength < 1.0:
            assert "-filter_complex" in graph
            assert "amix=inputs=2" in graph
            assert "normalize=0" in graph
            assert "-map [aout]" in graph
        else:
            assert "amix" not in graph
            assert "-map 1:a" in graph

    pcm = {name: decode_pcm(ffmpeg_path, path) for name, path in outputs.items()}
    neutral_pcm = decode_pcm(ffmpeg_path, neutral_output)
    assert pcm["weak"] != neutral_pcm
    assert pcm["medium"] != neutral_pcm
    assert pcm["strong"] != neutral_pcm
    assert pcm["weak"] != pcm["medium"]
    assert pcm["weak"] != pcm["strong"]
    assert pcm["medium"] != pcm["strong"]
