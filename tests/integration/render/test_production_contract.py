"""Integration tests for the production render contract and effect plans."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.cli import main
from video_uniq_engine.render.profiles import UNIQ_SEGMENT_SPEED_V1_ID, Profile
from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration

UNIQ_SEGMENT_SPEED_V1_RECIPE_VERSION = (
    "460a14ae91839aa7c0fb1b636fa83685bcc558342ae3c0b2d21ef221ac0d48c6"
)


def _sha256(path: Path) -> str:
    """Hash a file independently of the engine helper."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _result(path: Path) -> dict[str, Any]:
    """Read a result document."""
    return json.loads(path.read_text(encoding="utf-8"))


def _render(
    source: Path,
    output: Path,
    result: Path,
    *,
    copy_index: int = 3,
    attempt: int = 1,
    profile: str = "test/profile",
) -> int:
    """Run the exact production CLI contract in-process."""
    return main(
        [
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
    )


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
    assert payload["engine_version"]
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
    """An unregistered profile never renders an output."""
    output = tmp_path / "unknown.mp4"
    result = tmp_path / "unknown.json"

    assert _render(synthetic_source, output, result, profile="missing/profile") == 1
    payload = _result(result)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "unknown_profile"
    assert payload["error"]["retryable"] is False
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
    assert first["effects"][0]["params"] == {
        "distribution": "uniform",
        "factor_max": 1.04,
        "factor_min": 0.96,
        "intensity_max": 0.08,
        "intensity_min": 0.04,
    }
    assert first["output_sha256"] == second["output_sha256"]
    assert {key: value for key, value in first.items() if key != "timings_ms"} == {
        key: value for key, value in second.items() if key != "timings_ms"
    }
