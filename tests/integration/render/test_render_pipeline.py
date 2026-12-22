"""Integration tests: real FFmpeg render, QC and determinism."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.cli import main
from video_uniq_engine.qc import metrics
from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration


def _write_job(
    path: Path,
    source: Path,
    output: Path,
    *,
    seed: int = 42,
    params: dict[str, Any] | None = None,
) -> Path:
    """Write one absolute-path job document."""
    effect_params = params or {
        "intensity_min": 0.04,
        "intensity_max": 0.08,
        "factor_min": 0.96,
        "factor_max": 1.04,
        "distribution": "uniform",
    }
    payload = {
        "schema_version": 1,
        "input": str(source),
        "output": str(output),
        "seed": seed,
        "recipe": {"effects": [{"name": "segment_speed", "params": effect_params}]},
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _run(job: Path, result: Path) -> int:
    """Run the CLI in-process and return its exit code."""
    return main(["render", "--job", str(job), "--result", str(result)])


def _result(path: Path) -> dict[str, Any]:
    """Read the result document."""
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    """Hash a file independently of the engine helper."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _decode(ffmpeg: str, path: Path, selector: str) -> None:
    """Decode one stream to the end with a separate FFmpeg process."""
    subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-map", selector, "-f", "null", "-"],
        check=True,
        capture_output=True,
    )


def _video_frame_count(ffprobe: str, path: Path) -> int:
    """Count decoded video frames independently of the engine probe."""
    completed = subprocess.run(
        [
            ffprobe,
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


def test_synthetic_video_with_audio_renders_and_passes_qc(
    synthetic_source: Path,
    tmp_path: Path,
    ffmpeg_path: str,
) -> None:
    """A full job publishes a decodable output with audio and a passed QC."""
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    job = _write_job(tmp_path / "job.json", synthetic_source, output)

    assert _run(job, result_path) == 0
    payload = _result(result_path)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["segments"]
    assert payload["filter_complex"]
    assert "trim=start=" in payload["filter_complex"]
    assert "atempo=" in payload["filter_complex"]
    assert "concat=" in payload["filter_complex"]
    assert len(payload["source_sha256"]) == 64
    assert len(payload["output_sha256"]) == 64
    assert payload["source_sha256"] != payload["output_sha256"]
    assert output.exists()
    assert _sha256(output) == payload["output_sha256"]
    assert _sha256(synthetic_source) == payload["source_sha256"]

    source_info = probe_media(synthetic_source)
    output_info = probe_media(output)
    assert output_info.has_audio is True
    assert output_info.width == source_info.width
    assert output_info.height == source_info.height
    tolerance = max(0.15, 2 / output_info.fps)
    assert abs(output_info.duration - payload["expected_duration"]) <= tolerance
    _decode(ffmpeg_path, output, "0:v:0")
    _decode(ffmpeg_path, output, "0:a:0")


def test_failing_guard_check_reports_qc_and_leaves_no_output(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unexpected black interval fails QC with a failed result and no output."""
    real_measure = metrics.measure_video
    output = tmp_path / "failed-output.mp4"

    def measure(path: Path) -> metrics.VideoMetrics:
        measured = real_measure(path)
        if path.name != synthetic_source.name:
            return metrics.VideoMetrics(
                black=((0.4, 0.6),),
                freeze=measured.freeze,
                crop=measured.crop,
                stats=measured.stats,
            )
        return measured

    monkeypatch.setattr(metrics, "measure_video", measure)
    result_path = tmp_path / "failed-result.json"
    job = _write_job(tmp_path / "failed-job.json", synthetic_source, output)

    assert _run(job, result_path) == 1
    payload = _result(result_path)
    checks = {check["name"]: check for check in payload["qc"]["checks"]}

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "qc_failed"
    assert payload["error"]["step"] == "qc"
    assert "black_frames" in payload["error"]["message"]
    assert payload["qc"]["passed"] is False
    assert checks["black_frames"]["status"] == "fail"
    assert checks["black_frames"]["metrics"]["unexpected_black_intervals"] == 1
    assert not output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


@pytest.mark.parametrize("factor", [0.5, 2.0])
def test_extreme_speed_factors_pass_frame_rate_and_av_duration_qc(
    synthetic_source: Path,
    tmp_path: Path,
    ffmpeg_path: str,
    factor: float,
) -> None:
    """The full allowed factor range passes QC without weakening any check."""
    output = tmp_path / f"factor-{factor}.mp4"
    result_path = tmp_path / f"factor-{factor}.json"
    params = {
        "intensity_min": 0.04,
        "intensity_max": 0.08,
        "factor_min": factor,
        "factor_max": factor,
        "distribution": "uniform",
    }
    job = _write_job(
        tmp_path / f"job-{factor}.json",
        synthetic_source,
        output,
        params=params,
    )

    assert _run(job, result_path) == 0
    payload = _result(result_path)
    checks = {check["name"]: check for check in payload["qc"]["checks"]}

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert len(payload["segments"]) > 1
    assert checks["frame_rate"]["status"] == "pass"
    assert checks["av_duration"]["status"] == "pass"
    assert output.exists()

    source_info = probe_media(synthetic_source)
    output_info = probe_media(output)
    assert output_info.nominal_fps == pytest.approx(source_info.nominal_fps * factor, rel=0.05)
    assert output_info.video_duration is not None
    assert output_info.audio_duration is not None
    assert abs(output_info.video_duration - output_info.audio_duration) <= 0.2

    ffprobe = str(Path(ffmpeg_path).with_name("ffprobe"))
    assert _video_frame_count(ffprobe, output) == _video_frame_count(ffprobe, synthetic_source)


def test_same_seed_gives_identical_segments_and_graph(
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """Two runs of the same job and seed produce the same plan."""
    first_output = tmp_path / "first.mp4"
    first_result = tmp_path / "first.json"
    second_output = tmp_path / "second.mp4"
    second_result = tmp_path / "second.json"
    first_job = _write_job(tmp_path / "first_job.json", synthetic_source, first_output)
    second_job = _write_job(tmp_path / "second_job.json", synthetic_source, second_output)

    assert _run(first_job, first_result) == 0
    assert _run(second_job, second_result) == 0
    first = _result(first_result)
    second = _result(second_result)

    assert first["segments"] == second["segments"]
    assert first["filter_complex"] == second["filter_complex"]
    assert first["params"] == second["params"]
    assert first["seed"] == second["seed"] == 42
    assert first["output_sha256"] == second["output_sha256"]
    assert _sha256(first_output) == _sha256(second_output) == first["output_sha256"]


def test_existing_output_is_rejected_without_overwriting(
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """A repeated run with the same output path keeps the first file."""
    output = tmp_path / "output.mp4"
    first_job = _write_job(tmp_path / "first_job.json", synthetic_source, output)
    assert _run(first_job, tmp_path / "first.json") == 0
    original = output.read_bytes()
    original_hash = _sha256(output)

    second_job = _write_job(tmp_path / "second_job.json", synthetic_source, output)
    second_result = tmp_path / "second.json"
    assert _run(second_job, second_result) == 1
    payload = _result(second_result)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "output_exists"
    assert output.read_bytes() == original
    assert _sha256(output) == original_hash


def test_silent_source_renders_video_only(
    silent_source: Path,
    tmp_path: Path,
) -> None:
    """Without input audio the graph and output contain video only."""
    output = tmp_path / "silent-output.mp4"
    result_path = tmp_path / "silent-result.json"
    job = _write_job(tmp_path / "silent-job.json", silent_source, output)

    assert _run(job, result_path) == 0
    payload = _result(result_path)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert "atrim" not in payload["filter_complex"]
    assert "atempo" not in payload["filter_complex"]
    assert probe_media(output).has_audio is False


def test_uniform_source_scene_does_not_fail_qc(
    green_source: Path,
    tmp_path: Path,
) -> None:
    """A source that is already solid green is not reported as a new defect."""
    output = tmp_path / "green-output.mp4"
    result_path = tmp_path / "green-result.json"
    job = _write_job(tmp_path / "green-job.json", green_source, output)

    assert _run(job, result_path) == 0
    payload = _result(result_path)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["qc"]["suspicious_timestamps"] == []


def test_odd_dimensions_are_rejected_before_render(
    odd_source: Path,
    tmp_path: Path,
) -> None:
    """Odd frame sizes fail with an explicit error and no output."""
    output = tmp_path / "odd-output.mp4"
    result_path = tmp_path / "odd-result.json"
    job = _write_job(tmp_path / "odd-job.json", odd_source, output)

    assert _run(job, result_path) == 1
    payload = _result(result_path)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "odd_dimensions"
    assert not output.exists()


def test_multiple_audio_streams_are_rejected(
    multi_audio_source: Path,
    tmp_path: Path,
) -> None:
    """Extra streams are rejected instead of being silently dropped."""
    output = tmp_path / "multi-output.mp4"
    result_path = tmp_path / "multi-result.json"
    job = _write_job(tmp_path / "multi-job.json", multi_audio_source, output)

    assert _run(job, result_path) == 1
    payload = _result(result_path)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "unsupported_streams"
    assert not output.exists()


def test_short_source_still_produces_one_valid_segment(
    short_source: Path,
    tmp_path: Path,
) -> None:
    """A very short timeline never yields an empty trim or an infinite loop."""
    output = tmp_path / "short-output.mp4"
    result_path = tmp_path / "short-result.json"
    job = _write_job(
        tmp_path / "short-job.json",
        short_source,
        output,
        params={
            "intensity_min": 0.3,
            "intensity_max": 0.9,
            "factor_min": 0.96,
            "factor_max": 1.04,
            "distribution": "uniform",
        },
    )

    assert _run(job, result_path) == 0
    payload = _result(result_path)

    assert payload["status"] == "completed"
    assert payload["segments"]
    assert payload["segments"][0]["start"] == 0.0
    assert payload["qc"]["passed"] is True
