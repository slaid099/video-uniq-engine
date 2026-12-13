"""Integration tests for the micro-cut pre-pass on audio and silent sources."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.integration.render.wave_helpers import (
    qcheck,
    read_result,
    register_effect,
    render,
)

from video_uniq_engine.effects.micro_cuts import _black_windows, build_micro_cuts_filter
from video_uniq_engine.qc import frames
from video_uniq_engine.qc.checks import run_qc
from video_uniq_engine.render.ffmpeg_cmd import run_render_ffmpeg
from video_uniq_engine.render.publish import sha256_file
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile
from video_uniq_engine.schemas.result.models import Segment
from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration


def test_micro_cuts_keep_audio_in_sync_and_clean_temporaries(
    long_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Jump cuts shorten video and audio together and leave no temp files."""
    profile = register_effect(monkeypatch, "micro_cuts")
    output = tmp_path / "micro-jump.mp4"
    result = tmp_path / "micro-jump.json"

    assert render(long_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["duration_after"] < 6.0
    assert payload["expected_duration"] < 6.0
    assert abs(payload["duration_after"] - payload["expected_duration"]) <= 0.15
    assert rendered.has_audio is True
    assert qcheck(payload, "av_duration")["status"] == "pass"
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_micro_cuts_black_flash_extends_the_timeline(
    long_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Black flashes insert A/V silence and keep both streams aligned."""
    profile = register_effect(monkeypatch, "micro_cuts", {"micro_cuts_mode": "black_flash"})
    output = tmp_path / "micro-black.mp4"
    result = tmp_path / "micro-black.json"

    assert render(long_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["duration_after"] > 6.0
    assert abs(payload["duration_after"] - payload["expected_duration"]) <= 0.15
    assert rendered.has_audio is True
    assert qcheck(payload, "av_duration")["status"] == "pass"


def test_black_flash_passes_qc_when_two_inserts_hit_the_sample(
    long_source: Path,
    tmp_path: Path,
) -> None:
    """Two sampled black flashes are declared output, not QC defects."""
    positions = [0.70, 1.05]
    graph, expected = build_micro_cuts_filter(
        6.0,
        positions,
        0.15,
        width=320,
        height=240,
        fps=30.0,
        has_audio=True,
        mode="black_flash",
    )
    assert graph is not None
    output = tmp_path / "micro-black-fixed.mp4"
    run_render_ffmpeg(long_source, output, graph, True)
    categories = frames.classify_frames(frames.sample_frames(output))
    black = {index for index, category in enumerate(categories) if "black" in category}
    windows = _black_windows(6.0, positions, 0.15)
    sampled = {(index + 0.5) / frames.SAMPLE_FPS for index in range(len(categories))}
    hit = {
        time for time in sampled if any(window.start <= time <= window.end for window in windows)
    }
    report = run_qc(
        source=probe_media(long_source),
        output=probe_media(output),
        segments=[Segment(start=0.0, end=6.0, speed=1.0)],
        expected_duration=expected,
        input_sha256=sha256_file(long_source),
        output_sha256=sha256_file(output),
        qc_profile=QcProfile(
            expected_geometry=Geometry(width=320, height=240),
            intentional_solid_windows=windows,
        ),
    )

    assert any(index + 1 in black for index in black)
    assert {0.75, 1.25} <= hit
    assert report.passed is True
    assert report.suspicious_timestamps == ()
    assert next(check for check in report.checks if check.name == "uniform_frames").status != "fail"


def test_micro_cuts_render_active_on_a_silent_source(
    long_silent_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An active jump-cut pre-pass shortens a silent source without audio."""
    profile = register_effect(monkeypatch, "micro_cuts")
    output = tmp_path / "micro-silent.mp4"
    result = tmp_path / "micro-silent.json"

    assert render(long_silent_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["duration_after"] < 6.0
    assert abs(payload["duration_after"] - payload["expected_duration"]) <= 0.15
    assert rendered.audio_streams == 0
    assert rendered.has_audio is False
    assert list(tmp_path.glob(".*.tmp.mp4")) == []
