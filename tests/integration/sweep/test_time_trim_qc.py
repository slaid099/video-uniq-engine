"""time_trim keeps QC on the shifted source timeline."""

from __future__ import annotations

import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_helpers import read_result, register_effect, render

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.schemas.qc.models import QcExpectations

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def black_scene_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """A three-second source with a black scene in the middle and audio."""
    destination = tmp_path_factory.mktemp("trim-black") / "source.mp4"
    subprocess.run(
        [
            ffmpeg_path,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=1.0",
            "-f",
            "lavfi",
            "-i",
            "color=black:size=320x240:rate=30:duration=0.3",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=1.7",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=3",
            "-filter_complex",
            "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
            "-map",
            "[v]",
            "-map",
            "3:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )
    return destination


def test_short_trim_keeps_qc_on_the_shifted_timeline(
    black_scene_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 0.15 s trim skips comparisons and still inherits the black scene."""
    monkeypatch.setitem(
        EFFECT_REGISTRY,
        "time_trim",
        replace(EFFECT_REGISTRY["time_trim"], qc_expectations=QcExpectations()),
    )
    profile = register_effect(
        monkeypatch,
        "time_trim",
        {
            "time_trim_start_seconds_min": 0.15,
            "time_trim_start_seconds_max": 0.15,
            "time_trim_end_seconds_min": 0.0,
            "time_trim_end_seconds_max": 0.0,
        },
    )
    output = tmp_path / "trim.mp4"
    result = tmp_path / "trim.json"

    assert render(black_scene_source, output, result, profile) == 0
    payload: dict[str, Any] = read_result(result)
    checks = {check["name"]: check for check in payload["qc"]["checks"]}

    assert payload["effects"][0]["applied"] is True
    for name in ("ssim", "psnr"):
        assert checks[name]["status"] == "skip"
        assert checks[name]["reason"] == "time_map_required"
    assert checks["vmaf"]["status"] == "skip"
    assert checks["vmaf"]["reason"] in {"time_map_required", "vmaf_unavailable"}
    black = checks["black_frames"]
    assert black["status"] == "pass"
    assert black["metrics"]["unexpected_black_intervals"] == 0
