"""Fixtures for the audio wave integration tests."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

_STEREO_AUDIO = "aevalsrc=0.5*sin(2*PI*440*t)|0.5*sin(2*PI*660*t):s=48000:d=3"
_STEREO_AUDIO_44100 = "aevalsrc=0.5*sin(2*PI*440*t)|0.5*sin(2*PI*660*t):s=44100:d=3"
_VIDEO = "testsrc2=size=320x240:rate=30:duration=3"


def _generate(
    ffmpeg: str,
    destination: Path,
    *,
    video_source: str,
    audio_sources: tuple[str, ...] = (),
    audio_args: tuple[str, ...] = (),
) -> Path:
    """Encode one synthetic source entirely from FFmpeg lavfi inputs."""
    args = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", video_source]
    for source in audio_sources:
        args.extend(["-f", "lavfi", "-i", source])
    args.extend(["-map", "0:v:0"])
    for index in range(len(audio_sources)):
        args.extend(["-map", f"{index + 1}:a:0"])
    args.extend(["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"])
    if audio_sources:
        args.extend(["-c:a", "aac", "-b:a", "128k", *audio_args, "-shortest"])
    args.append(str(destination))
    subprocess.run(args, check=True, capture_output=True)
    return destination


def _audio_asset(ffmpeg: str, destination: Path, *, frequency: int, duration: float) -> Path:
    """Encode one small external WAV asset for replacement tests."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={frequency}:sample_rate=44100:duration={duration}",
            "-ac",
            "2",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )
    return destination


@pytest.fixture(scope="session")
def stereo_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A three-second 48 kHz stereo source with distinct L/R tones."""
    directory = tmp_path_factory.mktemp("audio-stereo")
    return _generate(
        ffmpeg_path,
        directory / "stereo.mp4",
        video_source=_VIDEO,
        audio_sources=(_STEREO_AUDIO,),
    )


@pytest.fixture(scope="session")
def mono_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A three-second 48 kHz mono source."""
    directory = tmp_path_factory.mktemp("audio-mono")
    return _generate(
        ffmpeg_path,
        directory / "mono.mp4",
        video_source=_VIDEO,
        audio_sources=("sine=frequency=440:sample_rate=48000:duration=3",),
    )


@pytest.fixture(scope="session")
def rate44100_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A three-second 44.1 kHz stereo source."""
    directory = tmp_path_factory.mktemp("audio-44100")
    return _generate(
        ffmpeg_path,
        directory / "stereo-44100.mp4",
        video_source=_VIDEO,
        audio_sources=(_STEREO_AUDIO_44100,),
    )


@pytest.fixture(scope="session")
def silent_audio_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A three-second stereo source whose audio track is digital silence."""
    directory = tmp_path_factory.mktemp("audio-silent-track")
    return _generate(
        ffmpeg_path,
        directory / "silent-track.mp4",
        video_source=_VIDEO,
        audio_sources=("anullsrc=r=48000:cl=stereo:d=3",),
    )


@pytest.fixture(scope="session")
def audio_asset_root(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """An asset root with deterministic short and long replacement pools."""
    root = tmp_path_factory.mktemp("audio-assets")
    _audio_asset(ffmpeg_path, root / "audio" / "a.wav", frequency=880, duration=1.0)
    _audio_asset(ffmpeg_path, root / "audio" / "b.wav", frequency=660, duration=2.0)
    _audio_asset(ffmpeg_path, root / "short" / "only.wav", frequency=550, duration=0.5)
    _audio_asset(ffmpeg_path, root / "long" / "only.wav", frequency=770, duration=6.0)
    return root


@pytest.fixture(autouse=True)
def _asset_root(monkeypatch: pytest.MonkeyPatch, audio_asset_root: Path) -> None:
    """Point every audio test at the generated asset root."""
    monkeypatch.setenv("VIDEO_UNIQ_ENGINE_ASSET_ROOTS", str(audio_asset_root))
