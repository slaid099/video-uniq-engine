"""Shared media fixtures generated with the local FFmpeg build."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


def _generate(
    ffmpeg: str,
    destination: Path,
    *,
    video_source: str,
    audio_sources: tuple[str, ...] = (),
    pixel_format: str = "yuv420p",
    video_codec: str = "libx264",
    color_args: tuple[str, ...] = (),
    shortest: bool = True,
) -> Path:
    """Encode one synthetic source entirely from FFmpeg lavfi inputs."""
    args = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", video_source]
    for source in audio_sources:
        args.extend(["-f", "lavfi", "-i", source])
    args.extend(["-map", "0:v:0"])
    for index in range(len(audio_sources)):
        args.extend(["-map", f"{index + 1}:a:0"])
    args.extend(["-c:v", video_codec])
    if video_codec == "libx264":
        args.extend(["-preset", "ultrafast"])
    args.extend(["-pix_fmt", pixel_format, *color_args])
    if audio_sources:
        args.extend(["-c:a", "aac", "-b:a", "128k"])
        if shortest:
            args.append("-shortest")
    args.append(str(destination))
    subprocess.run(args, check=True, capture_output=True)
    return destination


@pytest.fixture(scope="session")
def ffmpeg_path() -> str:
    """Resolve FFmpeg or fail with an actionable message."""
    path = shutil.which("ffmpeg")
    if path is None:
        pytest.fail("integration tests require ffmpeg and ffprobe on PATH")
    return path


@pytest.fixture(scope="session")
def synthetic_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A moving three-second video with one audio stream, tagged BT.709/tv."""
    directory = tmp_path_factory.mktemp("synthetic")
    return _generate(
        ffmpeg_path,
        directory / "synthetic.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=3",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=3",),
        color_args=(
            "-color_range",
            "tv",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
        ),
    )


@pytest.fixture(scope="session")
def untagged_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A moving three-second video whose color tags are unset."""
    directory = tmp_path_factory.mktemp("untagged")
    return _generate(
        ffmpeg_path,
        directory / "untagged.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=3",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=3",),
    )


@pytest.fixture(scope="session")
def pal_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A PAL source tagged BT.470BG, which older scale builds name differently."""
    directory = tmp_path_factory.mktemp("pal")
    return _generate(
        ffmpeg_path,
        directory / "pal.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=2",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=2",),
        color_args=("-color_range", "tv", "-colorspace", "bt470bg"),
    )


@pytest.fixture(scope="session")
def full_range_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A full-range yuvj420p source tagged BT.709."""
    directory = tmp_path_factory.mktemp("full-range")
    return _generate(
        ffmpeg_path,
        directory / "full-range.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=2",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=2",),
        pixel_format="yuvj420p",
        color_args=("-color_range", "pc", "-colorspace", "bt709"),
    )


@pytest.fixture(scope="session")
def ten_bit_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A 10-bit full-range source tagged BT.709."""
    directory = tmp_path_factory.mktemp("ten-bit")
    return _generate(
        ffmpeg_path,
        directory / "ten-bit.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=2",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=2",),
        pixel_format="yuv420p10le",
        color_args=("-color_range", "pc", "-colorspace", "bt709"),
    )


@pytest.fixture(scope="session")
def silent_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A moving two-second video without audio."""
    directory = tmp_path_factory.mktemp("silent")
    return _generate(
        ffmpeg_path,
        directory / "silent.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=2",
    )


@pytest.fixture(scope="session")
def green_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A source that is uniformly green, to prove no QC false positive."""
    directory = tmp_path_factory.mktemp("green")
    return _generate(
        ffmpeg_path,
        directory / "green.mp4",
        video_source="color=c=green:size=320x240:rate=30:duration=2",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=2",),
    )


@pytest.fixture(scope="session")
def vertical_green_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A uniformly green portrait source, to prove no rotated black corners."""
    directory = tmp_path_factory.mktemp("green-portrait")
    return _generate(
        ffmpeg_path,
        directory / "green-portrait.mp4",
        video_source="color=c=green:size=240x320:rate=30:duration=2",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=2",),
    )


@pytest.fixture(scope="session")
def short_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A 0.2-second video with audio, close to the frame minimum."""
    directory = tmp_path_factory.mktemp("short")
    return _generate(
        ffmpeg_path,
        directory / "short.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=0.2",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=0.2",),
    )


@pytest.fixture(scope="session")
def ten_fps_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A one-second 10 fps source, to prove frame-rate scaling off 30 fps."""
    directory = tmp_path_factory.mktemp("ten-fps")
    return _generate(
        ffmpeg_path,
        directory / "ten-fps.mp4",
        video_source="testsrc2=size=320x240:rate=10:duration=1",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=1",),
    )


@pytest.fixture(scope="session")
def one_frame_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A single-frame 0.1-second source, the shortest timeline input."""
    directory = tmp_path_factory.mktemp("one-frame")
    return _generate(
        ffmpeg_path,
        directory / "one-frame.mp4",
        video_source="testsrc2=size=320x240:rate=10:duration=0.1",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=0.1",),
    )


@pytest.fixture(scope="session")
def two_frame_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A two-frame 0.2-second source, enough for one blended frame."""
    directory = tmp_path_factory.mktemp("two-frame")
    return _generate(
        ffmpeg_path,
        directory / "two-frame.mp4",
        video_source="testsrc2=size=320x240:rate=10:duration=0.2",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=0.2",),
    )


@pytest.fixture(scope="session")
def short_audio_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A two-second video whose audio stream ends after half a second."""
    directory = tmp_path_factory.mktemp("short-audio")
    return _generate(
        ffmpeg_path,
        directory / "short-audio.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=2",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=0.5",),
        color_args=(
            "-color_range",
            "tv",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
        ),
        shortest=False,
    )


@pytest.fixture(scope="session")
def long_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A six-second video with audio, long enough for micro cuts."""
    directory = tmp_path_factory.mktemp("long")
    return _generate(
        ffmpeg_path,
        directory / "long.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=6",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=6",),
    )


@pytest.fixture(scope="session")
def long_silent_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A six-second video without audio, long enough for micro cuts."""
    directory = tmp_path_factory.mktemp("long-silent")
    return _generate(
        ffmpeg_path,
        directory / "long-silent.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=6",
    )


@pytest.fixture(scope="session")
def tiny_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A three-second 4x4 video with audio, for small-frame safety."""
    directory = tmp_path_factory.mktemp("tiny")
    return _generate(
        ffmpeg_path,
        directory / "tiny.mp4",
        video_source="testsrc2=size=4x4:rate=30:duration=3",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=3",),
    )


@pytest.fixture(scope="session")
def small_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A slowly moving 16x16 gradient video with audio, for small-frame safety."""
    directory = tmp_path_factory.mktemp("small")
    return _generate(
        ffmpeg_path,
        directory / "small.mp4",
        video_source=(
            "gradients=size=16x16:rate=30:duration=3:speed=0.05:c0=blue:c1=yellow:seed=1"
        ),
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=3",),
    )


@pytest.fixture(scope="session")
def hd_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A short 1080p source with audio, block-aligned at block size eight."""
    directory = tmp_path_factory.mktemp("hd")
    return _generate(
        ffmpeg_path,
        directory / "hd.mp4",
        video_source="testsrc2=size=1920x1080:rate=30:duration=0.5",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=0.5",),
        color_args=(
            "-color_range",
            "tv",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
        ),
    )


@pytest.fixture(scope="session")
def one_block_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A short 8x8 source: exactly one DCT block at block size eight."""
    directory = tmp_path_factory.mktemp("one-block")
    return _generate(
        ffmpeg_path,
        directory / "one-block.mp4",
        video_source="testsrc2=size=8x8:rate=30:duration=0.5",
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=0.5",),
        color_args=(
            "-color_range",
            "tv",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
        ),
    )


@pytest.fixture(scope="session")
def odd_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A deterministic moving source with an odd frame width and no dark edges."""
    directory = tmp_path_factory.mktemp("odd")
    return _generate(
        ffmpeg_path,
        directory / "odd.mp4",
        video_source=(
            "gradients=size=321x240:rate=30:duration=1:speed=0.05:c0=blue:c1=yellow:seed=1"
        ),
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=1",),
        pixel_format="yuv444p",
        video_codec="libx264",
    )


@pytest.fixture(scope="session")
def multi_audio_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A source with two audio streams that the engine must reject."""
    directory = tmp_path_factory.mktemp("multi-audio")
    return _generate(
        ffmpeg_path,
        directory / "multi-audio.mp4",
        video_source="testsrc2=size=320x240:rate=30:duration=1",
        audio_sources=(
            "sine=frequency=440:sample_rate=48000:duration=1",
            "sine=frequency=880:sample_rate=48000:duration=1",
        ),
    )
