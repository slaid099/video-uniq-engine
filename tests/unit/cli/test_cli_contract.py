"""CLI contract tests for the production render command."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.cli import main
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import UNIQ_SEGMENT_SPEED_V1_ID
from video_uniq_engine.render.validate import load_request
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
    assert request.seed is None
    assert request.max_output_bytes == 50_000_000
    assert request.max_output_bytes_source == "default"
    assert set(request.model_dump()) == {
        "schema_version",
        "input",
        "output",
        "profile",
        "copy_index",
        "attempt",
        "result",
        "seed",
        "overlay_manifest",
        "max_output_bytes",
    }
    assert request.overlay_manifest is None


@pytest.mark.parametrize(
    "override",
    [
        ["--effects", "segment_speed"],
        ["--opacity", "0.5"],
    ],
)
def test_production_render_rejects_engine_internal_overrides(
    override: list[str],
    tmp_path: Path,
) -> None:
    """Effects and FFmpeg details can never be injected through argv."""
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


@pytest.mark.parametrize("seed", ["0", str(2**64 - 1)])
def test_production_render_accepts_explicit_seed(
    seed: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Explicit seeds at both inclusive bounds reach the typed request."""
    calls: list[RenderRequest] = []

    def fake_run(request: RenderRequest) -> int:
        calls.append(request)
        return 0

    monkeypatch.setattr("video_uniq_engine.cli.run_render_request", fake_run)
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
            "3",
            "--attempt",
            "1",
            "--seed",
            seed,
            "--result",
            str(tmp_path / "result.json"),
        ]
    )

    assert code == 0
    assert calls[0].seed == int(seed)


@pytest.mark.parametrize("seed", ["-1", str(2**64), "1.5", "abc"])
def test_invalid_seed_is_rejected(seed: str, tmp_path: Path) -> None:
    """Non-integer seeds fail argparse; out-of-range seeds fail validation."""
    result = tmp_path / "result.json"
    argv = [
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
        "--seed",
        seed,
        "--result",
        str(result),
    ]
    if seed in {"1.5", "abc"}:
        with pytest.raises(SystemExit) as excinfo:
            main(argv)
        assert excinfo.value.code == 2
        assert not result.exists()
        return
    assert main(argv) == 1
    payload = _result(result)
    assert payload["error"]["code"] == "invalid_job"
    assert payload["error"]["step"] == "validate"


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
    assert payload["error"]["step"] == "validate"
    assert payload["engine_commit"]
    assert payload["input_path"] is None
    assert payload["output_path"] is None
    assert payload["repeat_command"] is None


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
    assert payload["error"]["step"] == "validate"
    assert payload["repeat_command"] is None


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
    assert payload["error"]["step"] == "validate"


@pytest.mark.parametrize(
    "override",
    [
        ["--seed", "0"],
        ["--seed", "42"],
        ["--dry-run"],
    ],
)
def test_job_mode_rejects_seed_and_dry_run(
    override: list[str],
    tmp_path: Path,
) -> None:
    """Seed and dry-run belong to production mode only."""
    result = tmp_path / "result.json"

    code = main(
        [
            "render",
            "--job",
            str(tmp_path / "job.json"),
            "--result",
            str(result),
            *override,
        ]
    )
    payload = _result(result)

    assert code == 1
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "invalid_job"
    assert payload["error"]["step"] == "validate"


def test_job_mode_without_result_keeps_argparse_error(tmp_path: Path) -> None:
    """Legacy mixing without --result still fails as argparse usage."""
    with pytest.raises(SystemExit) as excinfo:
        main(["render", "--job", str(tmp_path / "job.json"), "--dry-run"])

    assert excinfo.value.code == 2


def test_dry_run_failure_prints_stderr_without_writing_files(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A dry-run error never creates output or result files."""
    output = tmp_path / "output.mp4"
    result = tmp_path / "result.json"

    code = main(
        [
            "render",
            "--dry-run",
            "--input",
            str(tmp_path / "missing.mp4"),
            "--output",
            str(output),
            "--profile",
            UNIQ_SEGMENT_SPEED_V1_ID,
            "--copy-index",
            "3",
            "--attempt",
            "1",
            "--result",
            str(result),
        ]
    )
    captured = capsys.readouterr()

    assert code == 1
    assert captured.out == ""
    assert captured.err.startswith("video-uniq-engine: input_not_found: ")
    assert not output.exists()
    assert not result.exists()


def test_production_render_accepts_an_explicit_output_cap(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """An explicit cap reaches the typed request and is marked external."""
    calls: list[RenderRequest] = []

    def fake_run(request: RenderRequest) -> int:
        calls.append(request)
        return 0

    monkeypatch.setattr("video_uniq_engine.cli.run_render_request", fake_run)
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
            "0",
            "--attempt",
            "0",
            "--max-output-bytes",
            "1234567",
            "--result",
            str(tmp_path / "result.json"),
        ]
    )

    assert code == 0
    assert calls[0].max_output_bytes == 1_234_567
    assert calls[0].max_output_bytes_source == "external"


@pytest.mark.parametrize("value", ["1.5", "abc", ""])
def test_non_integer_max_output_bytes_is_an_argparse_error(
    value: str,
    tmp_path: Path,
) -> None:
    """A non-integer cap fails as a usage error before any request exists."""
    result = tmp_path / "result.json"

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
                "0",
                "--attempt",
                "0",
                "--max-output-bytes",
                value,
                "--result",
                str(result),
            ]
        )

    assert excinfo.value.code == 2
    assert not result.exists()


@pytest.mark.parametrize("value", ["0", "-1"])
def test_non_positive_max_output_bytes_writes_permanent_failure(
    value: str,
    tmp_path: Path,
) -> None:
    """A non-positive cap is rejected at validation, never replaced by default."""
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
            "0",
            "--attempt",
            "0",
            "--max-output-bytes",
            value,
            "--result",
            str(result),
        ]
    )
    payload = _result(result)

    assert code == 1
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "invalid_job"
    assert payload["error"]["step"] == "validate"
    assert payload["error"]["retryable"] is False


def test_job_mode_rejects_max_output_bytes(tmp_path: Path) -> None:
    """The legacy job mode cannot bypass the engine-owned size policy."""
    result = tmp_path / "result.json"

    code = main(
        [
            "render",
            "--job",
            str(tmp_path / "job.json"),
            "--max-output-bytes",
            "1000",
            "--result",
            str(result),
        ]
    )
    payload = _result(result)

    assert code == 1
    assert payload["error"]["code"] == "invalid_job"
    assert payload["error"]["step"] == "validate"


@pytest.mark.parametrize("value", [None, 0, -1, 1.5, True, "1000", [], {}])
def test_render_request_rejects_invalid_max_output_bytes(
    value: object,
    tmp_path: Path,
) -> None:
    """Every invalid cap is a permanent validation failure, never a fallback."""
    payload = {
        "schema_version": 2,
        "input": str(tmp_path / "input.mp4"),
        "output": str(tmp_path / "output.mp4"),
        "profile": "test/profile",
        "copy_index": 0,
        "attempt": 0,
        "result": str(tmp_path / "result.json"),
        "max_output_bytes": value,
    }

    with pytest.raises(EngineError) as excinfo:
        load_request(payload)

    assert excinfo.value.code == "invalid_job"
    assert excinfo.value.step == "validate"


def test_render_request_marks_an_explicit_default_cap_external(tmp_path: Path) -> None:
    """A cap equal to the default is still explicit; omission stays default."""
    explicit = RenderRequest(
        input=tmp_path / "input.mp4",
        output=tmp_path / "output.mp4",
        profile="test/profile",
        copy_index=0,
        attempt=0,
        result=tmp_path / "result.json",
        max_output_bytes=50_000_000,
    )
    omitted = RenderRequest(
        input=tmp_path / "input.mp4",
        output=tmp_path / "output.mp4",
        profile="test/profile",
        copy_index=0,
        attempt=0,
        result=tmp_path / "result.json",
    )

    assert explicit.max_output_bytes_source == "external"
    assert omitted.max_output_bytes_source == "default"
    assert omitted.max_output_bytes == 50_000_000


def test_render_request_accepts_a_cap_above_two_hundred_megabytes(tmp_path: Path) -> None:
    """The engine validates only positivity; it knows no platform ceiling."""
    request = RenderRequest(
        input=tmp_path / "input.mp4",
        output=tmp_path / "output.mp4",
        profile="test/profile",
        copy_index=0,
        attempt=0,
        result=tmp_path / "result.json",
        max_output_bytes=500_000_000,
    )

    assert request.max_output_bytes == 500_000_000
    assert request.max_output_bytes_source == "external"
