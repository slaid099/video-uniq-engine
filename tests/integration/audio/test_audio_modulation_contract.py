"""Render contract of the clean ``audio_modulation`` effect on 9:16 video.

The source is a low-entropy 1080x1920 clip with a varying stereo track. The
test proves that every natural value changes the audio while video frames,
frame format, fps, duration, streams and properties stay intact and the output
obeys the strict ``size < min(max_output_bytes, 2 * source)`` gate.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from tests.integration.audio.audio_helpers import (
    assert_same_video,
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
    "0.35*sin(2*PI*(320+90*sin(2*PI*1.7*t))*t)+0.18*sin(2*PI*640*t)*sin(2*PI*2.3*t)"
    "|0.32*sin(2*PI*(410+70*cos(2*PI*1.3*t))*t)+0.16*sin(2*PI*820*t)*sin(2*PI*3.1*t)"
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
        args.extend(["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest"])
    subprocess.run([*args, str(destination)], check=True, capture_output=True)
    return destination


@pytest.fixture(scope="session")
def video_only_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """Encode a short video-only source without any audio stream."""
    directory = tmp_path_factory.mktemp("audio-modulation-video-only")
    return _encode(
        ffmpeg_path,
        directory / "video-only.mp4",
        video=(
            "color=c=0x203040:size=320x240:rate=30:duration=1.0,"
            "drawbox=x='mod(t*120,320)':y=40:w=80:h=80:color=white@1:t=fill"
        ),
    )


@pytest.fixture(scope="session")
def vertical_speech_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """Encode one 1080x1920 source with motion and a varying stereo track."""
    directory = tmp_path_factory.mktemp("audio-modulation")
    return _encode(
        ffmpeg_path,
        directory / "vertical.mp4",
        video=_VIDEO,
        audio=_AUDIO,
    )


def _values(
    depth: float,
    echo_decay: float,
    reverb_room: float,
    compression_ratio: float,
) -> dict[str, Any]:
    """Force one exact natural value set with both gates wide open."""
    return {
        "audio_modulation_probability_min": 1.0,
        "audio_modulation_probability_max": 1.0,
        "audio_modulation_channel_skip_min": 0.0,
        "audio_modulation_channel_skip_max": 0.0,
        "audio_modulation_depth_min": depth,
        "audio_modulation_depth_max": depth,
        "audio_modulation_rate_min": 4.0,
        "audio_modulation_rate_max": 4.0,
        "audio_modulation_echo_decay_min": echo_decay,
        "audio_modulation_echo_decay_max": echo_decay,
        "audio_modulation_reverb_room_min": reverb_room,
        "audio_modulation_reverb_room_max": reverb_room,
        "audio_modulation_compression_ratio_min": compression_ratio,
        "audio_modulation_compression_ratio_max": compression_ratio,
    }


def _rms(pcm: bytes) -> float:
    """Return the RMS of decoded signed 16-bit PCM."""
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float64) / 32768.0
    return float(np.sqrt(np.mean(samples**2)) + 1e-12)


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


def test_audio_modulation_changes_audio_and_keeps_the_video_contract(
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
            "audio_modulation",
            _values(*values),
            profile_id=f"test/modulation-{name}",
        )
        for name, values in (
            ("neutral", (0.1, 0.0, 0.0, 2.0)),
            ("weak", (0.2, 0.1, 0.15, 2.5)),
            ("medium", (0.45, 0.35, 0.4, 4.0)),
            ("strong", (0.7, 0.6, 0.7, 6.0)),
        )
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
        graph = payload["filter_complex"]
        assert "anoisesrc" not in graph and "amix" not in graph, name
        assert "audio_replace" not in graph, name

    source_pcm = decode_pcm(ffmpeg_path, source)
    neutral_pcm = decode_pcm(ffmpeg_path, outputs["neutral"])
    pcm = {name: decode_pcm(ffmpeg_path, outputs[name]) for name in ("weak", "medium", "strong")}
    assert neutral_pcm != source_pcm
    assert pcm["weak"] != neutral_pcm
    assert pcm["medium"] != pcm["weak"]
    assert pcm["strong"] != pcm["medium"]
    assert float_peak(ffmpeg_path, outputs["strong"]) < 1.0
    neutral_rms = _rms(neutral_pcm)
    for name, samples in pcm.items():
        assert _rms(samples) > 0.01, name
        # Echo taps and compression shift loudness slightly; the track must stay
        # in the same audible band instead of collapsing or jumping.
        assert abs(20.0 * np.log10(_rms(samples) / neutral_rms)) < 4.0, name
    assert_same_video(outputs["neutral"], outputs["strong"], ffmpeg_path)


def test_audio_modulation_replays_identical_bytes_for_the_same_seed(
    vertical_speech_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """The same seed and attempt produce the same graph, PCM and output."""
    profile = register_effect(
        monkeypatch,
        "audio_modulation",
        _values(0.5, 0.4, 0.5, 4.5),
    )
    first, first_output = _render(vertical_speech_source, profile, tmp_path, "first")
    second, second_output = _render(vertical_speech_source, profile, tmp_path, "second")

    assert first["filter_complex"] == second["filter_complex"]
    assert first["effects"] == second["effects"]
    assert first["output_sha256"] == second["output_sha256"]
    assert decode_pcm(ffmpeg_path, first_output) == decode_pcm(ffmpeg_path, second_output)


def test_video_only_source_completes_with_a_no_audio_skip(
    video_only_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A source without audio completes instead of failing the audio QC."""
    profile = register_effect(
        monkeypatch,
        "audio_modulation",
        _values(0.6, 0.5, 0.6, 5.0),
        profile_id="test/modulation-video-only",
    )
    payload, output = _render(video_only_source, profile, tmp_path, "video-only")

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["name"] == "audio_modulation"
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "no_audio"
    assert output.stat().st_size > 0


def test_audio_modulation_skips_with_zero_probability(
    vertical_speech_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A zero gate records a probability skip without touching the audio."""
    values = _values(0.6, 0.5, 0.6, 5.0)
    values["audio_modulation_probability_min"] = 0.0
    values["audio_modulation_probability_max"] = 0.0
    profile = register_effect(monkeypatch, "audio_modulation", values)
    payload, output = _render(vertical_speech_source, profile, tmp_path, "skipped")

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "probability_skip"
    assert output.stat().st_size > 0
