"""Render contract of the clean ``audio_stereo_expand`` effect on 9:16 video.

The source is a low-entropy 1080x1920 clip whose stereo track has a strong
centred tone plus two different side tones. The test proves that the widener
raises only the side component, keeps the mid and the mono fold-down intact,
keeps the centre dominant, and that video frames, format, fps, duration,
streams and properties stay intact and the output obeys the strict
``size < min(max_output_bytes, 2 * source)`` gate.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from tests.integration.audio.audio_helpers import (
    assert_same_video,
    band_energy,
    decode_pcm,
    float_peak,
)
from tests.integration.render.wave_helpers import qcheck, read_result, register_effect, render

from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration

_MAX_OUTPUT_BYTES = 50_000_000
_VIDEO = (
    "color=c=0x1a2b3c:size=1080x1920:rate=30:duration=2.5,"
    "drawbox=x='mod(t*320,1080)':y=220:w=300:h=300:color=white@1:t=fill"
)
_LEFT = "0.30*sin(2*PI*320*t)+0.10*sin(2*PI*900*t)+0.05*sin(2*PI*1800*t)"
_RIGHT = "0.30*sin(2*PI*320*t)+0.08*sin(2*PI*1300*t)+0.04*sin(2*PI*2400*t)"


def _encode(
    ffmpeg: str,
    destination: Path,
    *,
    audio: str,
) -> Path:
    """Encode one synthetic source from lavfi video and a stereo track."""
    args = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", _VIDEO]
    args.extend(["-f", "lavfi", "-i", f"aevalsrc={audio}:s=48000:d=2.5"])
    args.extend(["-map", "0:v:0", "-map", "1:a:0"])
    args.extend(["-c:v", "libx264", "-preset", "ultrafast", "-crf", "28"])
    args.extend(
        [
            "-pix_fmt",
            "yuv420p",
            "-af",
            "afade=t=in:st=0:d=0.05,afade=t=out:st=2.45:d=0.05",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
        ]
    )
    subprocess.run([*args, str(destination)], check=True, capture_output=True)
    return destination


@pytest.fixture(scope="session")
def vertical_stereo_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """Encode one 1080x1920 source with a centred tone and two side tones."""
    directory = tmp_path_factory.mktemp("audio-stereo-expand")
    return _encode(
        ffmpeg_path,
        directory / "vertical.mp4",
        audio=f"{_LEFT}|{_RIGHT}",
    )


@pytest.fixture(scope="session")
def vertical_mono_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """Encode one 1080x1920 source with a single mono track."""
    directory = tmp_path_factory.mktemp("audio-stereo-expand-mono")
    return _encode(ffmpeg_path, directory / "mono.mp4", audio=_LEFT)


def _values(width: float, mix: float = 0.5) -> dict[str, Any]:
    """Force one exact width/mix value with both gates wide open."""
    return {
        "audio_stereo_expand_probability_min": 1.0,
        "audio_stereo_expand_probability_max": 1.0,
        "audio_stereo_expand_channel_skip_min": 0.0,
        "audio_stereo_expand_channel_skip_max": 0.0,
        "audio_stereo_expand_width_min": width,
        "audio_stereo_expand_width_max": width,
        "audio_stereo_expand_mix_min": mix,
        "audio_stereo_expand_mix_max": mix,
    }


def _rms(samples: bytes | np.ndarray) -> float:
    """Return the RMS of decoded signed 16-bit PCM or a float sample array."""
    values = (
        np.frombuffer(samples, dtype="<i2").astype(np.float64) / 32768.0
        if isinstance(samples, bytes)
        else samples
    )
    return float(np.sqrt(np.mean(values**2)) + 1e-12)


def _channels(ffmpeg: str, path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Decode a render to its left and right float channels."""
    pcm = np.frombuffer(decode_pcm(ffmpeg, path), dtype="<i2").astype(np.float64) / 32768.0
    frames = pcm.reshape(-1, 2)
    return frames[:, 0], frames[:, 1]


def _image(ffmpeg: str, path: Path) -> tuple[float, float, float]:
    """Return the side, mid and mono-sum RMS of one render."""
    left, right = _channels(ffmpeg, path)
    return _rms((left - right) / 2.0), _rms((left + right) / 2.0), _rms(left + right)


def _render(
    source: Path,
    profile: Any,
    directory: Path,
    name: str,
    *,
    attempt: int = 1,
) -> tuple[dict[str, Any], Path]:
    """Render one profile and return its report and output path."""
    output = directory / f"{name}.mp4"
    result = directory / f"{name}.json"
    assert render(source, output, result, profile, attempt=attempt) == 0
    return read_result(result), output


def test_audio_stereo_expand_widens_the_side_and_keeps_the_video_contract(
    vertical_stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Values widen the image; centre, mono fold, video, QC and size hold."""
    source = vertical_stereo_source
    source_info = probe_media(source)
    profiles = {
        "zero": register_effect(
            monkeypatch,
            "audio_stereo_expand",
            _values(0.0, mix=0.3),
            profile_id="test/stereo-expand-zero",
        ),
        "weak": register_effect(
            monkeypatch,
            "audio_stereo_expand",
            _values(0.2, mix=0.2),
            profile_id="test/stereo-expand-weak",
        ),
        "medium": register_effect(
            monkeypatch,
            "audio_stereo_expand",
            _values(0.4, mix=0.3),
            profile_id="test/stereo-expand-medium",
        ),
        "strong": register_effect(
            monkeypatch,
            "audio_stereo_expand",
            _values(0.6, mix=0.5),
            profile_id="test/stereo-expand-strong",
        ),
    }
    reports: dict[str, dict[str, Any]] = {}
    outputs: dict[str, Path] = {}
    for name, profile in profiles.items():
        reports[name], outputs[name] = _render(source, profile, tmp_path, name)

    limit = min(_MAX_OUTPUT_BYTES, 2 * source.stat().st_size)
    for name, payload in reports.items():
        output = outputs[name]
        info = probe_media(output)
        assert payload["status"] == "completed", name
        assert payload["qc"]["passed"] is True, name
        for check in (
            "video_decode",
            "audio_stream",
            "audio_decode",
            "duration",
            "frame_size",
            "frame_rate",
            "audio_level",
        ):
            assert qcheck(payload, check)["status"] == "pass", (name, check)
        assert (info.width, info.height) == (1080, 1920), name
        assert info.video_streams == 1 and info.audio_streams == 1, name
        assert info.audio_sample_rate == 48000, name
        assert info.audio_channels == 2, name
        assert info.audio_channel_layout == "stereo", name
        assert info.nominal_fps == pytest.approx(source_info.nominal_fps, rel=0.01), name
        assert payload["duration_after"] == pytest.approx(payload["duration_before"], abs=0.15)
        size = output.stat().st_size
        assert size < limit, (name, size, limit)
        assert size < 2 * source.stat().st_size, name
        assert size < _MAX_OUTPUT_BYTES, name
        graph = payload["filter_complex"] or ""
        for token in ("anoisesrc", "audio_replace", "audio_stereo_swap", "channelmap"):
            assert token not in graph, (name, token)

    zero_side, zero_mid, zero_sum = _image(ffmpeg_path, outputs["zero"])
    weak_side, weak_mid, weak_sum = _image(ffmpeg_path, outputs["weak"])
    medium_side, medium_mid, medium_sum = _image(ffmpeg_path, outputs["medium"])
    strong_side, strong_mid, strong_sum = _image(ffmpeg_path, outputs["strong"])

    # Side gain is exactly 1 + mix * width, so every rung is wider than the last.
    assert zero_side < weak_side < medium_side < strong_side
    assert weak_side / zero_side == pytest.approx(1.04, abs=0.03)
    assert medium_side / zero_side == pytest.approx(1.12, abs=0.03)
    assert strong_side / zero_side == pytest.approx(1.30, abs=0.03)
    # The mid component and the mono fold-down are preserved by construction.
    for mid, total in ((weak_mid, weak_sum), (medium_mid, medium_sum), (strong_mid, strong_sum)):
        assert mid / zero_mid == pytest.approx(1.0, abs=0.02)
        assert total / zero_sum == pytest.approx(1.0, abs=0.02)
    # The centre still dominates the widened side.
    assert strong_side < strong_mid

    # The side term keeps its sign: a channel swap would invert this correlation.
    left_zero, right_zero = _channels(ffmpeg_path, outputs["zero"])
    left_strong, right_strong = _channels(ffmpeg_path, outputs["strong"])
    side_zero = (left_zero - right_zero) / 2.0
    side_strong = (left_strong - right_strong) / 2.0
    correlation = float(np.dot(side_zero, side_strong)) / (
        float(np.linalg.norm(side_zero)) * float(np.linalg.norm(side_strong)) + 1e-12
    )
    assert correlation > 0.9

    # The centred tone that carries the speech is still there at the same level.
    for name in ("weak", "medium", "strong"):
        assert band_energy(ffmpeg_path, outputs[name], 250.0, 400.0) == pytest.approx(
            band_energy(ffmpeg_path, outputs["zero"], 250.0, 400.0),
            abs=1.0,
        )
        assert _rms(decode_pcm(ffmpeg_path, outputs[name])) > 0.01
        assert float_peak(ffmpeg_path, outputs[name]) < 0.99

    assert_same_video(outputs["weak"], outputs["strong"], ffmpeg_path)
    zero_graph = reports["zero"]["filter_complex"] or ""
    assert "pan=" not in zero_graph
    assert reports["strong"]["effects"][0]["applied"] is True


def test_audio_stereo_expand_keeps_a_mono_source_as_an_explicit_skip(
    vertical_mono_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A mono source renders cleanly and records ``mono_source``, not a failure."""
    profile = register_effect(
        monkeypatch,
        "audio_stereo_expand",
        _values(0.6, mix=0.5),
        profile_id="test/stereo-expand-mono",
    )
    payload, output = _render(vertical_mono_source, profile, tmp_path, "mono")

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert qcheck(payload, "audio_stream")["status"] == "pass"
    assert qcheck(payload, "audio_level")["status"] == "pass"
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "mono_source"
    assert "pan=" not in (payload["filter_complex"] or "")
    info = probe_media(output)
    assert (info.width, info.height) == (1080, 1920)
    assert info.audio_channels == 1
    assert info.audio_channel_layout == "mono"
    assert _rms(decode_pcm(ffmpeg_path, output, channels=1)) > 0.01


def test_audio_stereo_expand_replays_identical_bytes_for_the_same_seed(
    vertical_stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same seed and attempt produce the same graph, PCM and output."""
    profile = register_effect(monkeypatch, "audio_stereo_expand", _values(0.4, mix=0.3))
    first, first_output = _render(vertical_stereo_source, profile, tmp_path, "first")
    second, second_output = _render(vertical_stereo_source, profile, tmp_path, "second")

    assert first["filter_complex"] == second["filter_complex"]
    assert first["effects"] == second["effects"]
    assert first["output_sha256"] == second["output_sha256"]
    assert first_output.read_bytes() == second_output.read_bytes()


def test_audio_stereo_expand_zero_probability_keeps_the_source(
    vertical_stereo_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A zero gate records a probability skip without touching the audio."""
    values = _values(0.6)
    values["audio_stereo_expand_probability_min"] = 0.0
    values["audio_stereo_expand_probability_max"] = 0.0
    profile = register_effect(monkeypatch, "audio_stereo_expand", values)
    payload, output = _render(vertical_stereo_source, profile, tmp_path, "skipped")

    identity = register_effect(monkeypatch, "audio_stereo_expand", _values(0.0))
    identity_payload, identity_output = _render(
        vertical_stereo_source, identity, tmp_path, "identity"
    )

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "probability_skip"
    skipped_graph = payload["filter_complex"] or ""
    identity_graph = identity_payload["filter_complex"] or ""
    assert "pan=" not in skipped_graph and "pan=" not in identity_graph
    assert identity_payload["effects"][0]["applied"] is True
    assert skipped_graph == identity_graph
    assert output.read_bytes() == identity_output.read_bytes()
