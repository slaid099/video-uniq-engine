"""Shared audio decoding and render-contract assertions."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from tests.integration.render.wave_helpers import qcheck

from video_uniq_engine.utils.ffmpeg import probe_media

__all__ = [
    "assert_audio_contract",
    "assert_same_video",
    "band_energy",
    "decode_pcm",
    "decode_rgb",
    "float_peak",
    "video_timeline",
]


def decode_pcm(
    ffmpeg: str,
    path: Path,
    *,
    rate: int = 48000,
    channels: int = 2,
) -> bytes:
    """Decode the first audio stream to raw signed 16-bit PCM."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-ar",
            str(rate),
            "-ac",
            str(channels),
            "-",
        ],
        check=True,
        capture_output=True,
    )
    if not completed.stdout:
        raise AssertionError(f"no PCM decoded from {path}")
    return completed.stdout


def decode_rgb(ffmpeg: str, path: Path) -> bytes:
    """Decode every video frame to raw RGB."""
    completed = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        check=True,
        capture_output=True,
    )
    if not completed.stdout:
        raise AssertionError(f"no RGB frame data decoded from {path}")
    return completed.stdout


def float_peak(ffmpeg: str, path: Path, *, rate: int = 48000) -> float:
    """Return the absolute sample peak of the decoded float PCM."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-f",
            "f32le",
            "-acodec",
            "pcm_f32le",
            "-ar",
            str(rate),
            "-ac",
            "2",
            "-",
        ],
        check=True,
        capture_output=True,
    )
    samples = np.frombuffer(completed.stdout, dtype="<f4")
    if samples.size == 0:
        raise AssertionError(f"no float PCM decoded from {path}")
    return float(np.abs(samples).max())


def band_energy(
    ffmpeg: str,
    path: Path,
    low: float,
    high: float,
    *,
    rate: int = 48000,
) -> float:
    """Return the mean spectral magnitude inside one band, in dBFS."""
    raw = decode_pcm(ffmpeg, path, rate=rate, channels=1)
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    block = 1 << 14
    if samples.size < block:
        raise AssertionError("audio is too short for a spectral block")
    frames = samples[: samples.size // block * block].reshape(-1, block)
    window = np.hanning(block)
    spectrum = np.abs(np.fft.rfft(frames * window, axis=1)).mean(axis=0)
    freqs = np.fft.rfftfreq(block, 1 / rate)
    band = spectrum[(freqs >= low) & (freqs <= high)]
    return float(20.0 * np.log10(np.sqrt(np.mean(band**2)) + 1e-12))


def assert_audio_contract(
    payload: dict[str, Any],
    source: Path,
    output: Path,
    ffmpeg: str,
    *,
    streams: int = 1,
    rate: int | None = None,
    channels: int | None = None,
    layout: str | None = None,
) -> None:
    """Assert decode, duration, stream count and declared audio properties."""
    source_info = probe_media(source)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert rendered.video_streams == 1
    assert rendered.audio_streams == streams
    assert payload["duration_after"] == pytest.approx(payload["duration_before"], abs=0.15)
    assert rendered.nominal_fps == pytest.approx(source_info.nominal_fps, rel=0.01)
    for check_name in ("video_decode", "audio_stream", "duration"):
        assert qcheck(payload, check_name)["status"] == "pass", check_name
    if streams == 0:
        return
    assert qcheck(payload, "av_duration")["status"] == "pass"
    assert qcheck(payload, "audio_decode")["status"] == "pass"
    declared = {check["name"] for check in payload["qc"]["checks"]}
    if rate is not None:
        assert rendered.audio_sample_rate == rate
        if "audio_sample_rate" in declared:
            assert qcheck(payload, "audio_sample_rate")["status"] == "pass"
    if channels is not None:
        assert rendered.audio_channels == channels
        if "audio_channels" in declared:
            assert qcheck(payload, "audio_channels")["status"] == "pass"
    if layout is not None:
        assert rendered.audio_channel_layout == layout
        if "audio_channel_layout" in declared:
            assert qcheck(payload, "audio_channel_layout")["status"] == "pass"
    assert decode_pcm(ffmpeg, output, rate=rate or 48000, channels=channels or 1)


def assert_same_video(left: Path, right: Path, ffmpeg: str) -> None:
    """Require two renders to decode to byte-identical video frames."""
    first = decode_rgb(ffmpeg, left)
    second = decode_rgb(ffmpeg, right)
    assert len(first) == len(second), "renders decoded to a different frame count"
    assert first == second, "audio processing changed the decoded video frames"


def video_timeline(ffmpeg: str, path: Path) -> tuple[float, float]:
    """Return the first video stream start time and the container duration."""
    sibling = Path(ffmpeg).with_name("ffprobe")
    ffprobe = str(sibling) if sibling.exists() else shutil.which("ffprobe")
    if ffprobe is None:
        raise AssertionError("ffprobe is required to inspect the video timeline")
    completed = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=start_time:format=duration",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(completed.stdout)
    streams = payload.get("streams") or []
    if not streams:
        raise AssertionError(f"no video stream reported by ffprobe for {path}")
    start_time = float(streams[0].get("start_time", 0.0))
    duration = float(payload["format"]["duration"])
    return start_time, duration
