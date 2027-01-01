"""Render contract of the clean ``audio_eq_tilt`` effect on 9:16 video.

The source is a low-entropy 1080x1920 clip with a multi-tone stereo track. The
test proves that the tilt changes the spectral balance in the declared
direction while the dry share keeps the source audible, and that video frames,
format, fps, duration, streams and properties stay intact and the output obeys
the strict ``size < min(max_output_bytes, 2 * source)`` gate.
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
_AUDIO = (
    "0.18*sin(2*PI*180*t)+0.16*sin(2*PI*360*t)+0.14*sin(2*PI*720*t)"
    "+0.12*sin(2*PI*1440*t)+0.10*sin(2*PI*2880*t)+0.08*sin(2*PI*5760*t)"
    "|0.17*sin(2*PI*220*t)+0.15*sin(2*PI*440*t)+0.13*sin(2*PI*880*t)"
    "+0.11*sin(2*PI*1760*t)+0.09*sin(2*PI*3520*t)+0.07*sin(2*PI*7040*t)"
)


def _encode(
    ffmpeg: str,
    destination: Path,
    *,
    video: str,
    audio: str | None = None,
) -> Path:
    """Encode one synthetic source from lavfi video and optional audio."""
    args = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", video]
    if audio is None:
        args.extend(["-c:v", "libx264", "-preset", "ultrafast", "-crf", "28"])
        args.extend(["-pix_fmt", "yuv420p", "-an"])
    else:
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
def vertical_speech_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """Encode one 1080x1920 source with motion and a multi-tone stereo track."""
    directory = tmp_path_factory.mktemp("audio-eq-tilt")
    return _encode(
        ffmpeg_path,
        directory / "vertical.mp4",
        video=_VIDEO,
        audio=_AUDIO,
    )


def _values(tilt_db: float, *, pivot_hz: float = 1000.0, mix: float = 1.0) -> dict[str, Any]:
    """Force one exact tilt/pivot/mix value with both gates wide open."""
    return {
        "audio_eq_tilt_probability_min": 1.0,
        "audio_eq_tilt_probability_max": 1.0,
        "audio_eq_tilt_channel_skip_min": 0.0,
        "audio_eq_tilt_channel_skip_max": 0.0,
        "audio_eq_tilt_tilt_db_min": tilt_db,
        "audio_eq_tilt_tilt_db_max": tilt_db,
        "audio_eq_tilt_pivot_hz_min": pivot_hz,
        "audio_eq_tilt_pivot_hz_max": pivot_hz,
        "audio_eq_tilt_mix_min": mix,
        "audio_eq_tilt_mix_max": mix,
    }


def _rms(pcm: bytes) -> float:
    """Return the RMS of decoded signed 16-bit PCM."""
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float64) / 32768.0
    return float(np.sqrt(np.mean(samples**2)) + 1e-12)


def _balance(ffmpeg: str, path: Path) -> float:
    """Return the high-band minus low-band energy of one render, in dB."""
    low = band_energy(ffmpeg, path, 120.0, 320.0)
    high = band_energy(ffmpeg, path, 3000.0, 7000.0)
    return high - low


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


def test_audio_eq_tilt_changes_the_balance_and_keeps_the_video_contract(
    vertical_speech_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Values differ audibly; video, streams, QC, duration and size hold."""
    source = vertical_speech_source
    source_info = probe_media(source)
    profiles = {
        name: register_effect(
            monkeypatch,
            "audio_eq_tilt",
            _values(*values),
            profile_id=f"test/eq-tilt-{name}",
        )
        for name, values in (
            ("warm", (-6.0,)),
            ("neutral", (0.0,)),
            ("weak", (2.0,)),
            ("strong", (6.0,)),
        )
    }
    profiles["dry"] = register_effect(
        monkeypatch,
        "audio_eq_tilt",
        _values(6.0, mix=0.1),
        profile_id="test/eq-tilt-dry",
    )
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
        if name != "neutral":
            assert "lowshelf=" in graph, name
        assert "anoisesrc" not in graph and "audio_replace" not in graph

    neutral_graph = reports["neutral"]["filter_complex"] or ""
    assert "lowshelf=" not in neutral_graph and "highshelf=" not in neutral_graph
    warm_balance = _balance(ffmpeg_path, outputs["warm"])
    neutral_balance = _balance(ffmpeg_path, outputs["neutral"])
    weak_balance = _balance(ffmpeg_path, outputs["weak"])
    strong_balance = _balance(ffmpeg_path, outputs["strong"])
    dry_balance = _balance(ffmpeg_path, outputs["dry"])
    assert warm_balance < neutral_balance < weak_balance < strong_balance
    assert strong_balance - warm_balance > 3.0
    # Both renders use the same 6 dB tilt and differ only in mix: the dry branch
    # must bypass the shelves, so the mostly-dry render stays close to neutral.
    assert dry_balance < strong_balance
    assert abs(dry_balance - neutral_balance) < abs(strong_balance - neutral_balance)

    neutral_pcm = decode_pcm(ffmpeg_path, outputs["neutral"])
    neutral_rms = _rms(neutral_pcm)
    assert decode_pcm(ffmpeg_path, outputs["dry"]) != decode_pcm(ffmpeg_path, outputs["strong"])
    for name in ("warm", "weak", "strong", "dry"):
        samples = decode_pcm(ffmpeg_path, outputs[name])
        assert samples != neutral_pcm, name
        assert _rms(samples) > 0.01, name
        # The dry share keeps the source within a few dB instead of collapsing.
        assert abs(20.0 * np.log10(_rms(samples) / neutral_rms)) < 6.0, name
        assert float_peak(ffmpeg_path, outputs[name]) < 0.99, name
    assert_same_video(outputs["warm"], outputs["strong"], ffmpeg_path)


def test_audio_eq_tilt_replays_identical_bytes_for_the_same_seed(
    vertical_speech_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same seed and attempt produce the same graph, PCM and output."""
    profile = register_effect(monkeypatch, "audio_eq_tilt", _values(4.0, mix=0.7))
    first, first_output = _render(vertical_speech_source, profile, tmp_path, "first")
    second, second_output = _render(vertical_speech_source, profile, tmp_path, "second")

    assert first["filter_complex"] == second["filter_complex"]
    assert first["effects"] == second["effects"]
    assert first["output_sha256"] == second["output_sha256"]
    assert first_output.read_bytes() == second_output.read_bytes()


def test_audio_eq_tilt_zero_probability_keeps_the_source(
    vertical_speech_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A zero gate records a probability skip without touching the audio."""
    values = _values(6.0)
    values["audio_eq_tilt_probability_min"] = 0.0
    values["audio_eq_tilt_probability_max"] = 0.0
    profile = register_effect(monkeypatch, "audio_eq_tilt", values)
    payload, output = _render(vertical_speech_source, profile, tmp_path, "skipped")

    identity = register_effect(monkeypatch, "audio_eq_tilt", _values(0.0))
    identity_payload, identity_output = _render(
        vertical_speech_source, identity, tmp_path, "identity"
    )

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "probability_skip"
    skipped_graph = payload["filter_complex"] or ""
    identity_graph = identity_payload["filter_complex"] or ""
    assert "lowshelf=" not in skipped_graph and "highshelf=" not in skipped_graph
    assert identity_payload["effects"][0]["applied"] is True
    assert "lowshelf=" not in identity_graph and "highshelf=" not in identity_graph
    assert skipped_graph == identity_graph
    assert output.read_bytes() == identity_output.read_bytes()
