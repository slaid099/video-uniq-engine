"""Shared render-contract assertions for the effect-wave integration tests."""

from __future__ import annotations

import re
import statistics
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from tests.integration.render.wave_helpers import qcheck

from video_uniq_engine.utils.ffmpeg import probe_media

__all__ = [
    "assert_measurable_change",
    "assert_render_contract",
    "decode_stream",
    "frame_count",
    "frame_pixel_delta",
    "pixel_delta",
    "signalstats",
    "ssim",
]


def decode_stream(ffmpeg: str, path: Path, selector: str) -> None:
    """Decode one stream to the end with a separate FFmpeg process."""
    subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-map", selector, "-f", "null", "-"],
        check=True,
        capture_output=True,
    )


def frame_count(ffmpeg: str, path: Path) -> int:
    """Count decoded video frames with the ffprobe matching the binary."""
    completed = subprocess.run(
        [
            str(Path(ffmpeg).parent / "ffprobe"),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            "stream=nb_read_frames",
            "-of",
            "csv=p=0",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return int(completed.stdout.strip())


def signalstats(path: Path, ffmpeg: str) -> tuple[float, float, float]:
    """Return mean YAVG, UAVG and VAVG over every decoded frame."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-vf",
            "signalstats,metadata=print:file=-",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    values: dict[str, list[float]] = {"YAVG": [], "UAVG": [], "VAVG": []}
    for line in completed.stdout.splitlines():
        for key, samples in values.items():
            prefix = f"lavfi.signalstats.{key}="
            if line.startswith(prefix):
                samples.append(float(line[len(prefix) :]))
    if not all(values.values()):
        raise AssertionError("signalstats returned no frames")
    return tuple(statistics.fmean(samples) for samples in values.values())  # type: ignore[return-value]


def pixel_delta(reference: Path, candidate: Path, ffmpeg: str) -> float:
    """Return the mean absolute RGB difference over every decoded frame."""
    left = _rgb_samples(reference, ffmpeg)
    right = _rgb_samples(candidate, ffmpeg)
    if left.shape != right.shape:
        raise AssertionError(f"frame data differs in size: {left.shape} vs {right.shape}")
    difference = np.abs(left.astype(np.int16) - right.astype(np.int16))
    return float(difference.mean())


def frame_pixel_delta(
    path: Path,
    ffmpeg: str,
    *,
    first: int = 0,
    last: int = -1,
) -> float:
    """Return the mean absolute RGB difference between two frames of one file."""
    info = probe_media(path)
    raw = _rgb_samples(path, ffmpeg)
    frame_bytes = info.width * info.height * 3
    if raw.size % frame_bytes != 0:
        raise AssertionError("unexpected raw video size")
    frames = raw.reshape(-1, info.height, info.width, 3)
    if len(frames) < 2:
        raise AssertionError("frame comparison needs at least two frames")
    difference = np.abs(
        frames[first].astype(np.int16) - frames[last].astype(np.int16),
    )
    return float(difference.mean())


def _rgb_samples(path: Path, ffmpeg: str) -> np.ndarray:
    """Decode one file to raw RGB samples independently of the engine."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        check=True,
        capture_output=True,
    )
    if not completed.stdout:
        raise AssertionError(f"no RGB frame data decoded from {path}")
    return np.frombuffer(completed.stdout, dtype=np.uint8)


def ssim(source: Path, output: Path, ffmpeg: str) -> float:
    """Return FFmpeg's overall SSIM between source and output."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-i",
            str(source),
            "-i",
            str(output),
            "-lavfi",
            "ssim",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    match = re.search(r"All:([0-9.]+)", completed.stderr)
    if match is None:
        raise AssertionError("SSIM output is missing the All value")
    return float(match.group(1))


def assert_render_contract(
    payload: dict[str, Any],
    source: Path,
    output: Path,
    ffmpeg: str,
    *,
    expected_size: tuple[int, int] | None = None,
) -> None:
    """Assert every frame, timing and color invariant of an active effect."""
    source_info = probe_media(source)
    rendered = probe_media(output)
    width, height = expected_size or (source_info.width, source_info.height)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert rendered.width == width
    assert rendered.height == height
    assert rendered.video_streams == 1 and rendered.audio_streams == 1
    assert payload["duration_after"] == pytest.approx(payload["duration_before"], abs=0.15)
    assert rendered.nominal_fps == pytest.approx(source_info.nominal_fps, rel=0.01)
    assert frame_count(ffmpeg, output) == frame_count(ffmpeg, source)
    assert (rendered.pix_fmt, rendered.color_range, rendered.colorspace) == (
        "yuv420p",
        "tv",
        "bt709",
    )
    for check_name in ("pixel_format", "color_range", "colorspace"):
        assert qcheck(payload, check_name)["status"] == "pass", check_name
    decode_stream(ffmpeg, output, "0:v:0")
    decode_stream(ffmpeg, output, "0:a:0")


def assert_measurable_change(
    source: Path,
    output: Path,
    neutral_output: Path,
    bounds: tuple[float | None, float, float | None],
    ffmpeg: str,
) -> None:
    """Compare the active output with both the source and the neutral variant.

    ``bounds`` is ``(minimum signalstats delta, maximum SSIM, minimum pixel
    delta)``. The signal term is optional because zero-mean grain changes the
    frame without moving the per-frame Y/U/V averages; the pixel term is the
    sensitive assertion for those effects.
    """
    min_delta, max_ssim, min_pixel_delta = bounds
    if min_delta is not None:
        source_stats = signalstats(source, ffmpeg)
        active_stats = signalstats(output, ffmpeg)
        neutral_stats = signalstats(neutral_output, ffmpeg)
        source_delta = sum(abs(a - b) for a, b in zip(active_stats, source_stats, strict=True))
        neutral_delta = sum(abs(a - b) for a, b in zip(active_stats, neutral_stats, strict=True))

        assert source_delta > min_delta
        assert neutral_delta > 0.01
    if min_pixel_delta is not None:
        assert pixel_delta(source, output, ffmpeg) > min_pixel_delta
        assert pixel_delta(neutral_output, output, ffmpeg) > min_pixel_delta
    assert ssim(source, output, ffmpeg) < max_ssim
