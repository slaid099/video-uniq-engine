"""Unit tests for baseline argument validation, output-dir rules and CLI errors."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.unit.calibration.baseline_support import (
    approvals,
    manifest,
    outcome,
    renderer,
    verdict,
)

from video_uniq_engine.calibration.baseline import run_baseline
from video_uniq_engine.calibration.cli import main as calibration_main
from video_uniq_engine.exceptions import EngineError


def _passing_judge(*args: Any, **kwargs: Any) -> Any:
    """Return a passed verdict for any comparison."""
    return outcome(verdict(passed=True))


def _expect_error(code: str, callable_obj: Any) -> EngineError:
    """Call a baseline action and assert its EngineError code."""
    with pytest.raises(EngineError) as excinfo:
        callable_obj()
    assert excinfo.value.code == code
    return excinfo.value


def test_invalid_copies_profiles_and_approvals_fail_before_render(tmp_path: Path) -> None:
    """Option, profile and approvals validation errors happen before rendering."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    approval_path = approvals(tmp_path, ["calib/audio-1", "calib/audio-2"])
    corpus = tmp_path / "corpus"
    _expect_error(
        "invalid_copies",
        lambda: run_baseline(
            corpus_manifest, corpus, tmp_path / "o1", approvals_path=approval_path, copies=0
        ),
    )
    _expect_error(
        "invalid_profiles",
        lambda: run_baseline(
            corpus_manifest,
            corpus,
            tmp_path / "o2",
            approvals_path=approval_path,
            profiles=["calib/audio-1", "calib/audio-1"],
        ),
    )
    _expect_error(
        "unknown_profile",
        lambda: run_baseline(
            corpus_manifest,
            corpus,
            tmp_path / "o3",
            approvals_path=approval_path,
            profiles=["calib/unknown"],
        ),
    )
    _expect_error(
        "approvals_not_found",
        lambda: run_baseline(
            corpus_manifest,
            corpus,
            tmp_path / "o4",
            approvals_path=tmp_path / "missing.json",
        ),
    )
    _expect_error(
        "empty_corpus",
        lambda: run_baseline(
            corpus_manifest,
            corpus,
            tmp_path / "o5",
            approvals_path=approval_path,
            category="music",
        ),
    )


def test_non_empty_output_dir_and_renders_conflict(tmp_path: Path) -> None:
    """Non-empty output dirs and renders-dir/output-dir collisions are rejected."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    approval_path = approvals(tmp_path, ["calib/audio-1"])
    corpus = tmp_path / "corpus"
    non_empty = tmp_path / "non-empty"
    non_empty.mkdir()
    (non_empty / "keep.txt").write_text("x", encoding="utf-8")
    _expect_error(
        "output_dir_not_empty",
        lambda: run_baseline(
            corpus_manifest,
            corpus,
            non_empty,
            approvals_path=approval_path,
            renderer=renderer,
            judge=_passing_judge,
        ),
    )
    renders = tmp_path / "renders"
    renders.mkdir()
    same = tmp_path / "same"
    _expect_error(
        "output_dir_conflict",
        lambda: run_baseline(
            corpus_manifest,
            corpus,
            same,
            approvals_path=approval_path,
            renders_dir=same,
        ),
    )
    assert not same.exists()
    nested = renders / "out"
    _expect_error(
        "output_dir_conflict",
        lambda: run_baseline(
            corpus_manifest,
            corpus,
            nested,
            approvals_path=approval_path,
            renders_dir=renders,
        ),
    )
    assert not nested.exists()


def test_cli_reports_json_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """CLI baseline returns JSON EngineError with exit code 1 before rendering."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(corpus_manifest.model_dump_json(), encoding="utf-8")
    output = tmp_path / "out"
    output.mkdir()
    (output / "existing").write_text("x", encoding="utf-8")
    code = calibration_main(
        [
            "baseline",
            "--manifest",
            str(manifest_path),
            "--corpus-dir",
            str(tmp_path / "corpus"),
            "--output-dir",
            str(output),
            "--approvals",
            str(approvals(tmp_path, ["calib/audio-1"])),
        ]
    )
    summary = json.loads(capsys.readouterr().out)
    assert code == 1
    assert summary["ok"] is False
    assert summary["error"]["code"] == "output_dir_not_empty"


@pytest.mark.parametrize("timeout", ["nan", "inf"])
def test_cli_rejects_non_finite_timeout(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    timeout: str,
) -> None:
    """CLI maps non-finite --timeout to invalid_timeout JSON with exit code 1."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(corpus_manifest.model_dump_json(), encoding="utf-8")
    code = calibration_main(
        [
            "baseline",
            "--manifest",
            str(manifest_path),
            "--corpus-dir",
            str(tmp_path / "corpus"),
            "--output-dir",
            str(tmp_path / "out"),
            "--approvals",
            str(approvals(tmp_path, ["calib/audio-1"])),
            "--timeout",
            timeout,
        ]
    )
    summary = json.loads(capsys.readouterr().out)
    assert code == 1
    assert summary["ok"] is False
    assert summary["error"]["code"] == "invalid_timeout"
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("cap", [0, -1])
def test_invalid_max_output_bytes_fails_before_render(cap: int, tmp_path: Path) -> None:
    """A non-positive cap is rejected, never replaced by the default."""
    corpus_manifest = manifest(tmp_path, [("voice", "clip.mp4")])

    error = _expect_error(
        "invalid_max_output_bytes",
        lambda: run_baseline(
            corpus_manifest,
            tmp_path / "corpus",
            tmp_path / "out",
            approvals_path=approvals(tmp_path, ["calib/audio-1"]),
            max_output_bytes=cap,
            renderer=renderer,
            judge=_passing_judge,
        ),
    )

    assert "positive integer" in error.message
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("command", ["baseline", "sweep"])
def test_calibration_cli_rejects_non_integer_max_output_bytes(
    command: str,
    tmp_path: Path,
) -> None:
    """Argparse rejects a non-integer cap for both calibration commands."""
    argv = [
        command,
        "--manifest",
        str(tmp_path / "manifest.json"),
        "--corpus-dir",
        str(tmp_path / "corpus"),
        "--output-dir",
        str(tmp_path / "out"),
    ]
    if command == "sweep":
        argv.extend(["--cases", str(tmp_path / "cases.json")])

    with pytest.raises(SystemExit) as excinfo:
        calibration_main([*argv, "--max-output-bytes", "1.5"])

    assert excinfo.value.code == 2


@pytest.mark.parametrize("command", ["baseline", "sweep"])
def test_calibration_cli_passes_max_output_bytes(
    command: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A valid cap is parsed as an integer and forwarded to the runner."""
    seen: dict[str, Any] = {}
    report = {"ok": True, "totals": {}}

    def fake_baseline(*args: Any, **kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return report

    def fake_sweep(*args: Any, **kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return report

    monkeypatch.setattr("video_uniq_engine.calibration.cli.load_manifest", lambda path: object())
    monkeypatch.setattr(
        "video_uniq_engine.calibration.cli.load_cases",
        lambda path: [],
    )
    monkeypatch.setattr("video_uniq_engine.calibration.cli.run_baseline", fake_baseline)
    monkeypatch.setattr("video_uniq_engine.calibration.cli.run_sweep", fake_sweep)
    argv = [
        command,
        "--manifest",
        str(tmp_path / "manifest.json"),
        "--corpus-dir",
        str(tmp_path / "corpus"),
        "--output-dir",
        str(tmp_path / "out"),
    ]
    if command == "sweep":
        argv.extend(["--cases", str(tmp_path / "cases.json")])

    code = calibration_main([*argv, "--max-output-bytes", "1234"])

    assert code == 0
    assert seen["max_output_bytes"] == 1234
