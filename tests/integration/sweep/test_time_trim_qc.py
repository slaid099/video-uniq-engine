"""time_trim keeps QC on the shifted source timeline."""

from __future__ import annotations

import math
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_helpers import read_result, register_effect, render

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.qc import frames, metrics, temporal_baseline
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile
from video_uniq_engine.utils.ffmpeg import probe_media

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
    """A 0.15 s trim maps source frames and still inherits the black scene."""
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
    assert payload["qc"]["passed"] is True
    assert checks["uniform_frames"]["status"] != "fail"
    assert checks["frame_rate"]["status"] == "pass"
    black = checks["black_frames"]
    assert black["status"] == "pass"
    assert black["metrics"]["unexpected_black_intervals"] == 0


@pytest.fixture(scope="module")
def alternating_video_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """A three-second video-only source that is bright every fifth frame."""
    destination = tmp_path_factory.mktemp("trim-video-only") / "source.mp4"
    subprocess.run(
        [
            ffmpeg_path,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "nullsrc=s=320x240:r=30:d=3",
            "-vf",
            "geq=lum='if(eq(mod(N,5),0),200,60)':cb=128:cr=128,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "10",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )
    return destination


def test_video_only_fractional_trim_maps_to_the_seek_selected_frame(
    alternating_video_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A video-only 0.15 s seek maps to frame five and uses its baseline."""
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
    output = tmp_path / "trim-video-only.mp4"
    result = tmp_path / "trim-video-only.json"

    assert render(alternating_video_source, output, result, profile, seed=0) == 0
    payload = read_result(result)
    source_info = probe_media(alternating_video_source)
    source_video = metrics.measure_video(alternating_video_source)
    output_video = metrics.measure_video(output)
    qc_profile = QcProfile.model_validate(payload["qc"]["profile"])
    fps = source_info.nominal_fps

    assert payload["qc"]["passed"] is True
    assert source_video.stats.yavg[4] < 100
    assert source_video.stats.yavg[5] > 150
    assert output_video.stats.yavg[0] > 150
    mapped = frames.map_output_time_to_source(
        output_video.stats.pts[0],
        [],
        source_start=qc_profile.source_start,
        source_fps=fps,
    )
    assert int(math.floor(mapped * fps + 1e-3)) == 5
    expected = temporal_baseline.expected_stats(
        output_video.stats.ydif,
        output_video.stats.pts,
        source_video.stats,
        qc_profile,
        (),
        fps,
        qc_profile.expected_fps or fps,
    )
    assert expected.ydif[1] == pytest.approx(output_video.stats.ydif[1], abs=10.0)
    assert expected.ydif[2] == pytest.approx(output_video.stats.ydif[2], abs=10.0)
    assert expected.ydif[2] < qc_profile.flicker_ydif
