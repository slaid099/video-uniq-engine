"""Fixtures and profile helpers for the objective effect sweep."""

from __future__ import annotations

import os
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.effect_matrix import SweepCase

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.effects.qc_merge import merge_expectations
from video_uniq_engine.render.profiles import PROFILE_REGISTRY, Profile, build_profile
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.qc.models import QcExpectations

pytestmark = pytest.mark.integration

_ASSET_ENV = "VIDEO_UNIQ_ENGINE_ASSET_ROOTS"


def _generate(ffmpeg: str, destination: Path, source: str, *extra: str) -> Path:
    """Encode one synthetic media file with the local FFmpeg build."""
    args = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", source, *extra, str(destination)]
    subprocess.run(args, check=True, capture_output=True)
    return destination


@pytest.fixture(scope="session")
def rotated_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A 320x240 clip whose display matrix rotates it to 240x320."""
    directory = tmp_path_factory.mktemp("sweep-rotated")
    base = _generate(
        ffmpeg_path,
        directory / "base.mp4",
        "testsrc2=size=320x240:rate=30:duration=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=48000:duration=2",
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
        "-shortest",
    )
    rotated = directory / "rotated.mp4"
    subprocess.run(
        [
            ffmpeg_path,
            "-v",
            "error",
            "-y",
            "-display_rotation",
            "90",
            "-i",
            str(base),
            "-c",
            "copy",
            str(rotated),
        ],
        check=True,
        capture_output=True,
    )
    return rotated


@pytest.fixture(scope="session")
def stereo_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A moving three-second clip with a two-channel audio stream."""
    destination = tmp_path_factory.mktemp("sweep-stereo") / "stereo.mp4"
    subprocess.run(
        [
            ffmpeg_path,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=3",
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
            "-ac",
            "2",
            "-shortest",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )
    return destination


@pytest.fixture(scope="session")
def bars_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A moving clip with intentional black letterbox bars."""
    return _generate(
        ffmpeg_path,
        tmp_path_factory.mktemp("sweep-bars") / "bars.mp4",
        "testsrc2=size=320x240:rate=30:duration=3",
        "-vf",
        "pad=320:320:0:40:black",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
    )


@pytest.fixture(scope="session")
def cornered_source(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """A green clip rotated a few degrees, leaving inherited black corners."""
    return _generate(
        ffmpeg_path,
        tmp_path_factory.mktemp("sweep-corners") / "corners.mp4",
        "color=c=green:size=320x240:rate=30:duration=3",
        "-vf",
        "rotate=15*PI/180:fillcolor=black",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
    )


@pytest.fixture(scope="session")
def sweep_asset_root(tmp_path_factory: pytest.TempPathFactory, ffmpeg_path: str) -> Path:
    """Generate overlay, background and replacement-audio assets."""
    root = tmp_path_factory.mktemp("sweep-assets")
    (root / "overlays").mkdir()
    (root / "backgrounds").mkdir()
    (root / "audio").mkdir()
    _generate(
        ffmpeg_path,
        root / "overlays" / "overlay.mp4",
        "testsrc2=size=160x120:rate=30:duration=1",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
    )
    _generate(
        ffmpeg_path,
        root / "backgrounds" / "bg_video.mp4",
        "testsrc2=size=320x240:rate=30:duration=1",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
    )
    _generate(
        ffmpeg_path,
        root / "audio" / "tone.wav",
        "sine=frequency=660:sample_rate=48000:duration=6",
        "-ac",
        "2",
    )
    return root


@pytest.fixture(autouse=True)
def sweep_assets(monkeypatch: pytest.MonkeyPatch, sweep_asset_root: Path) -> None:
    """Point the asset resolver at the generated sweep pool."""
    monkeypatch.setenv(_ASSET_ENV, os.fspath(sweep_asset_root))


@pytest.fixture
def build_sweep_profile(
    monkeypatch: pytest.MonkeyPatch,
) -> Any:
    """Return a helper that activates metric checks for one sweep case."""

    def build(case: SweepCase) -> Profile:
        definition = EFFECT_REGISTRY[case.effect]
        expect = merge_expectations([definition.qc_expectations, QcExpectations()])
        monkeypatch.setitem(
            EFFECT_REGISTRY,
            case.effect,
            replace(definition, qc_expectations=expect),
        )
        profile = build_profile(
            f"test/sweep-{case.effect}-{case.mode}",
            (ProfileEffect(name=case.effect, params=case.params),),
        )
        monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
        return profile

    return build
