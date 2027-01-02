"""Integration tests for the production render contract and effect plans."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine import __version__
from video_uniq_engine.cli import main
from video_uniq_engine.render.profiles import UNIQ_SEGMENT_SPEED_V1_ID, Profile
from video_uniq_engine.utils.ffmpeg import ffprobe_binary, probe_media

pytestmark = pytest.mark.integration

RELEASE_VERSION = "0.8.0"

UNIQ_SEGMENT_SPEED_V1_RECIPE_VERSION = (
    "ae0f474f50bab26d19440b6977cac8db75a885e3c7282c0460b1f47a0b457ab9"
)


def _sha256(path: Path) -> str:
    """Hash a file independently of the engine helper."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _result(path: Path) -> dict[str, Any]:
    """Read a result document."""
    return json.loads(path.read_text(encoding="utf-8"))


def _probe_document(path: Path) -> dict[str, Any]:
    """Return the ffprobe document of a rendered output."""
    completed = subprocess.run(
        [
            ffprobe_binary(),
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-show_chapters",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


def _assert_source_metadata_is_gone(path: Path) -> None:
    """Assert no source tag, chapter or rotation side data reaches the output."""
    document = _probe_document(path)
    format_tags = {
        str(key).lower(): str(value)
        for key, value in document.get("format", {}).get("tags", {}).items()
    }
    assert set(format_tags) <= {"compatible_brands", "major_brand", "minor_version"}
    assert document.get("chapters", []) == []
    for stream in document.get("streams", []):
        stream_tags = {
            str(key).lower(): str(value) for key, value in stream.get("tags", {}).items()
        }
        assert not {"comment", "creation_time", "device", "exif", "location", "title"} & set(
            stream_tags
        )
        assert not any("Source" in value or "2020-01-01" in value for value in stream_tags.values())
        for side_data in stream.get("side_data_list", []):
            assert side_data.get("rotation", 0) in (0, None)


def _render(
    source: Path,
    output: Path,
    result: Path,
    *,
    copy_index: int = 3,
    attempt: int = 1,
    profile: str = "test/profile",
    seed: int | None = None,
    dry_run: bool = False,
) -> int:
    """Run the exact production CLI contract in-process."""
    argv = [
        "render",
        "--input",
        str(source),
        "--output",
        str(output),
        "--profile",
        profile,
        "--copy-index",
        str(copy_index),
        "--attempt",
        str(attempt),
        "--result",
        str(result),
    ]
    if seed is not None:
        argv.extend(["--seed", str(seed)])
    if dry_run:
        argv.append("--dry-run")
    return main(argv)


def test_production_command_writes_the_full_v2_contract(
    test_profile: Profile,
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """The caller argv produces a completed v2 manifest with every field."""
    attempt_dir = tmp_path / "attempt"
    attempt_dir.mkdir()
    output = attempt_dir / "output.mp4"
    result = attempt_dir / "result.json"

    assert _render(synthetic_source, output, result) == 0
    payload = _result(result)

    assert payload["schema_version"] == 2
    assert payload["status"] == "completed"
    assert __version__ == RELEASE_VERSION
    assert payload["engine_version"] == __version__
    assert payload["engine_commit"]
    assert payload["input_path"] == str(synthetic_source)
    assert payload["output_path"] == str(output)
    assert payload["repeat_command"]
    assert "--seed" in payload["repeat_command"]
    assert payload["output_sha256"] == _sha256(output)
    assert payload["qc"]["passed"] is True
    assert payload["error"] is None
    assert payload["seed"] >= 0
    assert payload["recipe_version"] == test_profile.recipe_version
    assert payload["profile"] == "test/profile"
    assert payload["copy_index"] == 3
    assert payload["attempt"] == 1
    assert payload["source_sha256"] == _sha256(synthetic_source)
    assert payload["segments"]
    assert set(payload["timings_ms"]) == {"probe", "render", "qc", "total"}
    assert [effect["name"] for effect in payload["effects"]] == [
        "segment_speed",
        "test/flip",
    ]
    assert all(effect["applied"] is True for effect in payload["effects"])
    assert all(effect["reason"] is None for effect in payload["effects"])
    assert payload["effects"][0]["params"]["intensity_min"] == 0.1
    assert payload["effects"][1]["params"]["axis"] == "horizontal"
    assert payload["params"] == payload["effects"][0]["params"]
    assert "trim=start=" in payload["filter_complex"]
    assert "hflip" in payload["filter_complex"]
    assert probe_media(output).has_audio is True


def test_same_tuple_is_reproducible(
    test_profile: Profile,
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """The same request tuple yields the same seed, plan and output bytes."""
    first_output = tmp_path / "first.mp4"
    first_result = tmp_path / "first.json"
    second_output = tmp_path / "second.mp4"
    second_result = tmp_path / "second.json"

    assert _render(synthetic_source, first_output, first_result, attempt=1) == 0
    assert _render(synthetic_source, second_output, second_result, attempt=1) == 0
    first = _result(first_result)
    second = _result(second_result)

    assert first["seed"] == second["seed"]
    assert first["recipe_version"] == second["recipe_version"]
    assert first["segments"] == second["segments"]
    assert first["filter_complex"] == second["filter_complex"]
    assert first["effects"] == second["effects"]
    assert first["output_sha256"] == second["output_sha256"]


def test_another_attempt_uses_another_seed_and_result(
    test_profile: Profile,
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """The attempt number changes the seed, the plan and the rendered bytes."""
    first_output = tmp_path / "attempt-1.mp4"
    first_result = tmp_path / "attempt-1.json"
    second_output = tmp_path / "attempt-2.mp4"
    second_result = tmp_path / "attempt-2.json"

    assert _render(synthetic_source, first_output, first_result, attempt=1) == 0
    assert _render(synthetic_source, second_output, second_result, attempt=2) == 0
    first = _result(first_result)
    second = _result(second_result)

    assert first["seed"] != second["seed"]
    assert first["segments"] != second["segments"]
    assert first["filter_complex"] != second["filter_complex"]
    assert first["output_sha256"] != second["output_sha256"]


def test_silent_source_composes_the_same_plan_without_audio(
    test_profile: Profile,
    silent_source: Path,
    tmp_path: Path,
) -> None:
    """A silent source keeps the profile order and drops audio branches."""
    output = tmp_path / "silent.mp4"
    result = tmp_path / "silent.json"

    assert _render(silent_source, output, result) == 0
    payload = _result(result)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert [effect["name"] for effect in payload["effects"]] == [
        "segment_speed",
        "test/flip",
    ]
    assert "atempo" not in payload["filter_complex"]
    assert "hflip" in payload["filter_complex"]
    assert probe_media(output).has_audio is False


def test_unknown_profile_is_a_permanent_failure(
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """An unregistered reserved profile never renders an output."""
    output = tmp_path / "unknown.mp4"
    result = tmp_path / "unknown.json"

    assert _render(synthetic_source, output, result, profile="uniq/missing/profile") == 1
    payload = _result(result)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "unknown_profile"
    assert payload["error"]["retryable"] is False
    assert payload["error"]["step"] == "validate"
    assert payload["input_path"] == str(synthetic_source)
    assert payload["output_path"] == str(output)
    assert payload["repeat_command"] is not None
    assert not output.exists()


def test_production_uniq_profile_renders_a_reproducible_v2_result(
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """The uniq profile renders, passes QC and replays identically."""
    first_output = tmp_path / "uniq-1.mp4"
    first_result = tmp_path / "uniq-1.json"
    second_output = tmp_path / "uniq-2.mp4"
    second_result = tmp_path / "uniq-2.json"

    assert (
        _render(synthetic_source, first_output, first_result, profile=UNIQ_SEGMENT_SPEED_V1_ID) == 0
    )
    assert (
        _render(synthetic_source, second_output, second_result, profile=UNIQ_SEGMENT_SPEED_V1_ID)
        == 0
    )
    first = _result(first_result)
    second = _result(second_result)

    assert first["schema_version"] == 2
    assert first["status"] == "completed"
    assert first["profile"] == UNIQ_SEGMENT_SPEED_V1_ID
    assert first["recipe_version"] == UNIQ_SEGMENT_SPEED_V1_RECIPE_VERSION
    assert first["qc"]["passed"] is True
    assert first["error"] is None
    assert first_output.stat().st_size > 0
    assert probe_media(first_output).has_audio is True
    assert first["output_sha256"] == _sha256(first_output)
    assert first["source_sha256"] == _sha256(synthetic_source)
    assert [effect["name"] for effect in first["effects"]] == ["segment_speed"]
    _assert_source_metadata_is_gone(first_output)
    assert first["effects"][0]["params"] == {
        "distribution": "uniform",
        "factor_max": 1.04,
        "factor_min": 0.96,
        "intensity_max": 0.08,
        "intensity_min": 0.04,
    }
    assert first["output_sha256"] == second["output_sha256"]
    stable = {"timings_ms", "output_path", "repeat_command"}
    assert {key: value for key, value in first.items() if key not in stable} == {
        key: value for key, value in second.items() if key not in stable
    }


def test_explicit_seed_controls_the_plan_and_output(
    test_profile: Profile,
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """The same explicit seed replays exactly; another seed changes the render."""
    first_output = tmp_path / "seed-a-1.mp4"
    first_result = tmp_path / "seed-a-1.json"
    second_output = tmp_path / "seed-a-2.mp4"
    second_result = tmp_path / "seed-a-2.json"
    other_output = tmp_path / "seed-b.mp4"
    other_result = tmp_path / "seed-b.json"

    assert _render(synthetic_source, first_output, first_result, seed=101) == 0
    assert _render(synthetic_source, second_output, second_result, seed=101) == 0
    assert _render(synthetic_source, other_output, other_result, seed=202) == 0
    first = _result(first_result)
    second = _result(second_result)
    other = _result(other_result)

    assert first["seed"] == second["seed"] == 101
    assert other["seed"] == 202
    assert first["filter_complex"] == second["filter_complex"]
    assert first["effects"] == second["effects"]
    assert first["output_sha256"] == second["output_sha256"]
    assert first["filter_complex"] != other["filter_complex"]
    assert first["output_sha256"] != other["output_sha256"]


def test_dry_run_prints_the_plan_without_touching_existing_files(
    test_profile: Profile,
    synthetic_source: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Dry-run validates and plans, prints JSON and leaves files untouched."""
    output = tmp_path / "output.mp4"
    result = tmp_path / "result.json"
    output.write_bytes(b"existing output")
    result.write_text('{"existing": true}', encoding="utf-8")

    assert (
        _render(
            synthetic_source,
            output,
            result,
            seed=77,
            dry_run=True,
        )
        == 0
    )
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert payload["dry_run"] is True
    assert payload["profile"] == "test/profile"
    assert payload["recipe_version"] == test_profile.recipe_version
    assert payload["seed"] == 77
    assert payload["copy_index"] == 3
    assert payload["attempt"] == 1
    assert [effect["name"] for effect in payload["effects"]] == [
        "segment_speed",
        "test/flip",
    ]
    assert all(effect["applied"] is True for effect in payload["effects"])
    assert "--seed 77" in payload["repeat_command"]
    assert output.read_bytes() == b"existing output"
    assert result.read_text(encoding="utf-8") == '{"existing": true}'
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_broken_media_failure_reports_probe_step_and_tail(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A failed probe keeps the FFprobe tail, names the step and writes no output."""
    source = tmp_path / "broken.mp4"
    source.write_bytes(b"not a media file")
    output = tmp_path / "broken-output.mp4"
    result = tmp_path / "broken-result.json"

    assert _render(source, output, result, profile=UNIQ_SEGMENT_SPEED_V1_ID) == 1
    payload = _result(result)
    captured = capsys.readouterr()

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "probe_failed"
    assert payload["error"]["step"] == "probe"
    assert payload["error"]["message"]
    assert payload["input_path"] == str(source)
    assert payload["output_path"] == str(output)
    assert payload["repeat_command"] is not None
    assert payload["engine_commit"]
    assert not output.exists()
    assert "video-uniq-engine: probe_failed: " in captured.err
