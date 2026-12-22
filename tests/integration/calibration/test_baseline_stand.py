"""Integration test: baseline CLI with a fake Content ID judge executable."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.integration.calibration.baseline_stand_support import (
    JUDGE_VERSION,
    approvals,
    combined_renders,
    fake_judge,
    manifest,
)

from video_uniq_engine.calibration.cli import main

pytestmark = pytest.mark.integration


def _assert_baseline_header(
    report: dict,
    summary: dict,
    output: Path,
) -> None:
    """Assert top-level CLI summary and report metadata."""
    assert summary["ok"] is True
    assert summary["baseline_json"] == str((output / "baseline.json").resolve())
    assert summary["baseline_md"] == str((output / "baseline.md").resolve())
    assert summary["totals"]["comparisons"] == 6
    assert report["schema_version"] == 1
    assert report["ok"] is True
    assert report["judge_version"] == JUDGE_VERSION
    assert report["judge"]["judge_versions"] == [JUDGE_VERSION]
    assert report["filters"]["category"] == "voice"
    assert report["filters"]["split"] == "tune"
    assert report["filters"]["profiles"] == ["calib/audio-1"]


def _assert_baseline_items(report: dict) -> None:
    """Assert per-item verdicts, guard, timings and aggregates."""
    assert report["totals"]["passed"] == 4
    assert report["totals"]["failed"] == 2
    assert report["totals"]["qc_passed"] == 6
    assert report["aggregates"]["failure_codes"] == {
        "audio_fingerprint_match": 2,
        "video_fingerprint_match": 2,
    }
    kinds = [item["kind"] for item in report["items"]]
    assert kinds.count("original_vs_copy") == 3
    assert kinds.count("copy_vs_copy") == 3
    for item in report["items"]:
        assert item["video_id"] == "voice/a"
        assert item["category"] == "voice"
        assert item["verdict"]["judge_version"] == JUDGE_VERSION
        assert item["verdict"]["exit_code"] == 0
        assert item["guard"]["qc_passed"] is True
        assert item["guard"]["checks"][0]["status"] == "pass"
        assert item["timings_ms"]["render"]["render"] == 20
        assert item["timings_ms"]["judge"] >= 0


def test_baseline_cli_with_fake_judge_writes_report_and_keeps_renders_unchanged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI baseline judges existing renders with a fake executable and reports aggregates."""
    corpus_manifest, _corpus = manifest(tmp_path, [("voice", "a.mp4"), ("music", "b.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(corpus_manifest.model_dump_json(), encoding="utf-8")
    renders = combined_renders(tmp_path)
    before = sorted(str(path.relative_to(renders)) for path in renders.rglob("*"))
    judge_cmd = fake_judge(tmp_path)
    monkeypatch.setenv("JUDGE_MODE", "fail_copy1")
    monkeypatch.setenv("JUDGE_VERSION", JUDGE_VERSION)
    output = tmp_path / "baseline-out"
    code = main(
        [
            "baseline",
            "--manifest",
            str(manifest_path),
            "--corpus-dir",
            str(tmp_path / "corpus"),
            "--output-dir",
            str(output),
            "--approvals",
            str(approvals(tmp_path)),
            "--copies",
            "3",
            "--renders-dir",
            str(renders),
            "--judge-cmd",
            judge_cmd,
            "--category",
            "voice",
            "--split",
            "tune",
            "--timeout",
            "10",
        ]
    )
    summary = json.loads(capsys.readouterr().out)
    assert code == 0
    assert sorted(str(path.relative_to(renders)) for path in renders.rglob("*")) == before
    report = json.loads((output / "baseline.json").read_text(encoding="utf-8"))
    _assert_baseline_header(report, summary, output)
    _assert_baseline_items(report)
    md = (output / "baseline.md").read_text(encoding="utf-8")
    assert md.startswith("# Content ID baseline")
    assert "- Split: tune" in md
