"""CLI contract tests for the production render command."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.cli import main
from video_uniq_engine.schemas.job.models import RenderRequest


def _result(path: Path) -> dict[str, Any]:
    """Read a result document from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def test_production_render_parses_only_contract_arguments(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The exact caller command reaches render as a typed v2 request."""
    calls: list[RenderRequest] = []

    def fake_run(request: RenderRequest) -> int:
        calls.append(request)
        return 0

    monkeypatch.setattr("video_uniq_engine.cli.run_render_request", fake_run)
    source = tmp_path / "input.mp4"
    output = tmp_path / "attempt" / "output.mp4"
    result = tmp_path / "attempt" / "result.json"

    code = main(
        [
            "render",
            "--input",
            str(source),
            "--output",
            str(output),
            "--profile",
            "test/profile",
            "--copy-index",
            "3",
            "--attempt",
            "1",
            "--result",
            str(result),
        ]
    )

    assert code == 0
    assert len(calls) == 1
    request = calls[0]
    assert request.schema_version == 2
    assert request.input == source
    assert request.output == output
    assert request.profile == "test/profile"
    assert request.copy_index == 3
    assert request.attempt == 1
    assert request.result == result
    assert set(request.model_dump()) == {
        "schema_version",
        "input",
        "output",
        "profile",
        "copy_index",
        "attempt",
        "result",
    }


@pytest.mark.parametrize(
    "override",
    [
        ["--seed", "42"],
        ["--effects", "segment_speed"],
        ["--opacity", "0.5"],
    ],
)
def test_production_render_rejects_engine_internal_overrides(
    override: list[str],
    tmp_path: Path,
) -> None:
    """Effects, seeds and FFmpeg details can never be injected through argv."""
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "render",
                "--input",
                str(tmp_path / "input.mp4"),
                "--output",
                str(tmp_path / "output.mp4"),
                "--profile",
                "test/profile",
                "--copy-index",
                "3",
                "--attempt",
                "1",
                "--result",
                str(tmp_path / "result.json"),
                *override,
            ]
        )

    assert excinfo.value.code == 2


def test_missing_production_argument_writes_permanent_failure(tmp_path: Path) -> None:
    """A missing contract argument produces a failed result, not a render."""
    result = tmp_path / "result.json"

    code = main(
        [
            "render",
            "--input",
            str(tmp_path / "input.mp4"),
            "--result",
            str(result),
        ]
    )
    payload = _result(result)

    assert code == 1
    assert payload["schema_version"] == 2
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "invalid_job"
    assert payload["error"]["retryable"] is False


def test_invalid_copy_index_writes_permanent_failure(tmp_path: Path) -> None:
    """A non-integer copy index is rejected before paths or FFmpeg are touched."""
    result = tmp_path / "result.json"

    code = main(
        [
            "render",
            "--input",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path / "output.mp4"),
            "--profile",
            "test/profile",
            "--copy-index",
            "3.5",
            "--attempt",
            "1",
            "--result",
            str(result),
        ]
    )
    payload = _result(result)

    assert code == 1
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "invalid_job"
    assert payload["error"]["retryable"] is False


def test_job_mode_rejects_profile_arguments(tmp_path: Path) -> None:
    """The legacy job entry point cannot be used to bypass the profile registry."""
    result = tmp_path / "result.json"

    code = main(
        [
            "render",
            "--job",
            str(tmp_path / "job.json"),
            "--profile",
            "test/profile",
            "--result",
            str(result),
        ]
    )
    payload = _result(result)

    assert code == 1
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "invalid_job"
    assert payload["error"]["retryable"] is False
