"""Micro-cut pre-pass keeps QC on the shifted source timeline."""

from __future__ import annotations

import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_helpers import read_result, register_effect, render

from video_uniq_engine.effects import EFFECT_REGISTRY, micro_cuts
from video_uniq_engine.schemas.qc.models import QcExpectations

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def black_scene_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """A six-second source with a black scene from 2.0 s to 2.3 s and audio."""
    destination = tmp_path_factory.mktemp("micro-black-scene") / "source.mp4"
    subprocess.run(
        [
            ffmpeg_path,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=2.0",
            "-f",
            "lavfi",
            "-i",
            "color=black:size=320x240:rate=30:duration=0.3",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=3.7",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=6",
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


@pytest.fixture(scope="module")
def split_black_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """A six-second source with black scenes on both sides of a 0.2 s gap."""
    destination = tmp_path_factory.mktemp("micro-split-black") / "source.mp4"
    subprocess.run(
        [
            ffmpeg_path,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=0.8",
            "-f",
            "lavfi",
            "-i",
            "color=black:size=320x240:rate=30:duration=0.2",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=0.2",
            "-f",
            "lavfi",
            "-i",
            "color=black:size=320x240:rate=30:duration=0.2",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=4.6",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=6",
            "-filter_complex",
            "[0:v][1:v][2:v][3:v][4:v]concat=n=5:v=1:a=0[v]",
            "-map",
            "[v]",
            "-map",
            "5:a:0",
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


def _render(
    source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    name: str,
    *,
    cut_duration: float = 0.15,
) -> dict[str, Any]:
    """Render one fixed cut at 1.0 s in the requested mode."""
    monkeypatch.setitem(
        EFFECT_REGISTRY,
        "micro_cuts",
        replace(EFFECT_REGISTRY["micro_cuts"], qc_expectations=QcExpectations()),
    )
    monkeypatch.setattr(micro_cuts, "_positions", lambda *args, **kwargs: [1.0])
    profile = register_effect(
        monkeypatch,
        "micro_cuts",
        {
            "micro_cuts_count_min": 1,
            "micro_cuts_count_max": 1,
            "micro_cuts_duration_min": cut_duration,
            "micro_cuts_duration_max": cut_duration,
            "micro_cuts_mode": mode,
        },
        profile_id=f"test/micro-cuts-qc-{name}",
    )
    output = tmp_path / f"{name}.mp4"
    result = tmp_path / f"{name}.json"

    assert render(source, output, result, profile) == 0
    return read_result(result)


def _checks(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Index the QC checks by name."""
    return {check["name"]: check for check in payload["qc"]["checks"]}


def test_short_jump_cut_keeps_integrity_and_inherits_black(
    black_scene_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 0.15 s jump cut maps source frames and inherits the black scene."""
    payload = _render(black_scene_source, tmp_path, monkeypatch, "jump_cut", "jump")
    checks = _checks(payload)

    assert payload["status"] == "completed"
    assert payload["expected_duration"] < 6.0
    assert payload["qc"]["passed"] is True
    assert checks["uniform_frames"]["status"] != "fail"
    assert checks["frame_rate"]["status"] == "pass"
    black = checks["black_frames"]
    assert black["status"] == "pass"
    assert black["metrics"]["black_intervals"] >= 1
    assert black["metrics"]["unexpected_black_intervals"] == 0


def test_short_black_flash_keeps_integrity_and_inherits_black(
    black_scene_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 0.15 s black insert maps declared windows and inherits inherited black."""
    payload = _render(black_scene_source, tmp_path, monkeypatch, "black_flash", "flash")
    checks = _checks(payload)

    assert payload["status"] == "completed"
    assert payload["expected_duration"] > 6.0
    assert payload["qc"]["passed"] is True
    assert checks["uniform_frames"]["status"] != "fail"
    assert checks["frame_rate"]["status"] == "pass"
    black = checks["black_frames"]
    assert black["status"] == "pass"
    assert black["metrics"]["black_intervals"] >= 1
    assert black["metrics"]["unexpected_black_intervals"] == 0


def test_short_jump_cut_spanning_two_source_black_scenes_keeps_black_inherited(
    split_black_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cut joining source black scenes still maps each side to its black span."""
    payload = _render(
        split_black_source,
        tmp_path,
        monkeypatch,
        "jump_cut",
        "split-jump",
        cut_duration=0.2,
    )
    checks = _checks(payload)

    assert payload["status"] == "completed"
    assert payload["expected_duration"] == pytest.approx(5.8)
    assert payload["qc"]["passed"] is True
    black = checks["black_frames"]
    assert black["status"] == "pass"
    assert black["metrics"]["black_intervals"] >= 1
    assert black["metrics"]["unexpected_black_intervals"] == 0
