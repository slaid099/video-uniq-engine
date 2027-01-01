"""Render contract of the clean ``audio_room_reverb`` effect on 9:16 video.

The source is a low-entropy 1080x1920 clip whose stereo track carries eight
short tone bursts with a frequency hop between them. Every burst is followed by
a silent gap, so any energy left inside a gap comes only from the room tail:
that makes the tail measurable without a similarity metric, and the hop keeps
the reflections of one burst from cancelling the next one. The test proves that
the tail is real, ordered weak < medium < strong, that the original track stays
audible and dominant, that the tail never extends the duration, and that
format, streams, properties, QC and the strict
``size < min(max_output_bytes, 2 * source)`` gate hold.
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
_RATE = 48000
_CHANNELS = 2
_GAP = (1.42, 1.49)
_ACTIVE = (0.0, 2.4)
_VIDEO = (
    "color=c=0x1a2b3c:size=1080x1920:rate=30:duration=2.5,"
    "drawbox=x='mod(t*320,1080)':y=220:w=300:h=300:color=white@1:t=fill"
)
_GATE = "lt(mod(t,0.25),0.15)"
_STEP = "mod(floor(t/0.25),8)"
_LEFT = (
    f"{_GATE}*(0.15*sin(2*PI*(180+60*{_STEP})*t)"
    f"+0.08*sin(2*PI*(360+120*{_STEP})*t)"
    f"+0.05*sin(2*PI*(540+180*{_STEP})*t))"
)
_RIGHT = (
    f"{_GATE}*(0.14*sin(2*PI*(180+60*{_STEP})*t)"
    f"+0.07*sin(2*PI*(360+120*{_STEP})*t)"
    f"+0.05*sin(2*PI*(540+180*{_STEP})*t))"
)


def _encode(ffmpeg: str, destination: Path) -> Path:
    """Encode one synthetic source from lavfi video and a gapped stereo track."""
    args = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", _VIDEO]
    args.extend(["-f", "lavfi", "-i", f"aevalsrc='{_LEFT}|{_RIGHT}':s={_RATE}:d=2.5"])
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
def vertical_gapped_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """Encode one 1080x1920 source with two bursts and a silent gap."""
    directory = tmp_path_factory.mktemp("audio-room-reverb")
    return _encode(ffmpeg_path, directory / "vertical.mp4")


def _values(decay: float, pre_delay_ms: float, mix: float) -> dict[str, Any]:
    """Force one exact decay/pre-delay/mix value with both gates wide open."""
    return {
        "audio_room_reverb_probability_min": 1.0,
        "audio_room_reverb_probability_max": 1.0,
        "audio_room_reverb_channel_skip_min": 0.0,
        "audio_room_reverb_channel_skip_max": 0.0,
        "audio_room_reverb_decay_min": decay,
        "audio_room_reverb_decay_max": decay,
        "audio_room_reverb_pre_delay_ms_min": pre_delay_ms,
        "audio_room_reverb_pre_delay_ms_max": pre_delay_ms,
        "audio_room_reverb_mix_min": mix,
        "audio_room_reverb_mix_max": mix,
    }


def _frames(ffmpeg: str, path: Path) -> np.ndarray:
    """Decode a render to a float stereo sample matrix."""
    pcm = np.frombuffer(decode_pcm(ffmpeg, path, rate=_RATE, channels=_CHANNELS), dtype="<i2")
    return pcm.astype(np.float64).reshape(-1, _CHANNELS) / 32768.0


def _window_rms(frames: np.ndarray, window: tuple[float, float]) -> float:
    """Return the RMS of one time window of decoded stereo samples."""
    start, end = (int(value * _RATE) for value in window)
    block = frames[start:end]
    if not block.size:
        raise AssertionError("window is outside the decoded audio")
    return float(np.sqrt(np.mean(block**2)) + 1e-12)


def _correlation(
    first: np.ndarray,
    second: np.ndarray,
    window: tuple[float, float],
) -> float:
    """Return the sample correlation of two mono sums inside one window."""
    start, end = (int(value * _RATE) for value in window)
    left = first[start:end].sum(axis=1)
    right = second[start:end].sum(axis=1)
    count = min(left.size, right.size)
    return float(np.corrcoef(left[:count], right[:count])[0, 1])


def _render(
    source: Path,
    profile: Any,
    directory: Path,
    name: str,
    *,
    seed: int | None = None,
    attempt: int = 1,
) -> tuple[dict[str, Any], Path]:
    """Render one profile and return its report and output path."""
    output = directory / f"{name}.mp4"
    result = directory / f"{name}.json"
    assert render(source, output, result, profile, attempt=attempt, seed=seed) == 0
    return read_result(result), output


def test_audio_room_reverb_adds_a_real_ordered_tail_and_keeps_the_contract(
    vertical_gapped_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Values add a growing room tail; dry, video, QC, duration and size hold."""
    source = vertical_gapped_source
    source_info = probe_media(source)
    profiles = {
        name: register_effect(
            monkeypatch,
            "audio_room_reverb",
            _values(*values),
            profile_id=f"test/room-reverb-{name}",
        )
        for name, values in (
            ("weak", (0.15, 15.0, 0.15)),
            ("medium", (0.35, 30.0, 0.28)),
            ("strong", (0.6, 45.0, 0.4)),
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
        assert info.audio_sample_rate == _RATE, name
        assert info.audio_channels == 2, name
        assert info.audio_channel_layout == "stereo", name
        assert info.nominal_fps == pytest.approx(source_info.nominal_fps, rel=0.01), name
        assert payload["duration_after"] == pytest.approx(payload["duration_before"], abs=0.15)
        assert info.audio_duration == pytest.approx(source_info.audio_duration, abs=0.06), name
        size = output.stat().st_size
        assert size < limit, (name, size, limit)
        assert size < 2 * source.stat().st_size, name
        assert size < _MAX_OUTPUT_BYTES, name
        graph = payload["filter_complex"]
        assert "aecho=in_gain=0.0:out_gain=1.0:delays=" in graph
        assert "asplit=2[arrvdry][arrvwet]" in graph
        assert "amix=inputs=2" in graph
        assert "normalize=0" in graph
        assert "alimiter=" in graph
        assert "anoisesrc" not in graph
        assert "afir" not in graph
        assert "audio_replace" not in graph

    source_frames = _frames(ffmpeg_path, source)
    outputs_frames = {name: _frames(ffmpeg_path, outputs[name]) for name in reports}
    source_gap = _window_rms(source_frames, _GAP)
    gap = {name: _window_rms(frames, _GAP) for name, frames in outputs_frames.items()}

    # The gap holds no dry signal, so the energy left there is the room tail.
    assert gap["weak"] > max(source_gap * 3.0, 1e-6)
    assert gap["weak"] < gap["medium"] < gap["strong"]
    assert gap["strong"] > 0.01

    source_rms = _window_rms(source_frames, _ACTIVE)
    for name, frames in outputs_frames.items():
        assert _window_rms(frames, _ACTIVE) > 0.01, name
        # The dry track stays in place at unity, so the output is the same speech
        # plus a tail instead of a replacement.
        assert _correlation(source_frames, frames, _ACTIVE) > 0.9, name
        ratio = _window_rms(frames, _ACTIVE) / source_rms
        assert 0.95 < ratio < 1.12, (name, ratio)
        # A room tail is not a noise bed: the top band does not gain hiss.
        hiss = band_energy(ffmpeg_path, outputs[name], 7000.0, 15500.0)
        source_hiss = band_energy(ffmpeg_path, source, 7000.0, 15500.0)
        assert hiss < source_hiss + 3.0, (name, hiss, source_hiss)

    assert float_peak(ffmpeg_path, outputs["strong"]) < 0.95
    assert_same_video(outputs["weak"], outputs["strong"], ffmpeg_path)


def test_audio_room_reverb_replays_identical_bytes_for_the_same_seed(
    vertical_gapped_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """The same seed and attempt produce the same graph, PCM and output."""
    profile = register_effect(monkeypatch, "audio_room_reverb", _values(0.45, 35.0, 0.3))
    first, first_output = _render(vertical_gapped_source, profile, tmp_path, "first")
    second, second_output = _render(vertical_gapped_source, profile, tmp_path, "second")

    assert first["filter_complex"] == second["filter_complex"]
    assert first["effects"] == second["effects"]
    assert first["output_sha256"] == second["output_sha256"]
    assert decode_pcm(ffmpeg_path, first_output) == decode_pcm(ffmpeg_path, second_output)


def test_audio_room_reverb_skips_with_zero_probability(
    vertical_gapped_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A zero gate records a probability skip and leaves the source audio."""
    values = _values(0.5, 40.0, 0.35)
    values["audio_room_reverb_probability_min"] = 0.0
    values["audio_room_reverb_probability_max"] = 0.0
    profile = register_effect(monkeypatch, "audio_room_reverb", values)
    payload, output = _render(vertical_gapped_source, profile, tmp_path, "skipped")

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "probability_skip"
    graph = payload["filter_complex"]
    assert "aecho" not in graph
    assert "arrv" not in graph
    assert output.stat().st_size > 0

    source_frames = _frames(ffmpeg_path, vertical_gapped_source)
    skipped_frames = _frames(ffmpeg_path, output)
    # No tail is added: the gap keeps only the codec noise floor of the source.
    source_gap = _window_rms(source_frames, _GAP)
    skipped_gap = _window_rms(skipped_frames, _GAP)
    assert skipped_gap < source_gap * 1.5
    assert _correlation(source_frames, skipped_frames, _ACTIVE) > 0.999
