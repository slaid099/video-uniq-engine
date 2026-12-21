"""Unit tests for Content ID baseline orchestration and render-mode reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.unit.calibration.baseline_support import (
    JUDGE_VERSION,
    approvals,
    manifest,
    outcome,
    render_item,
    renderer,
    verdict,
)

from video_uniq_engine.calibration.baseline import run_baseline
from video_uniq_engine.calibration.baseline_judge import JudgeOutcome


def _copy1_judge(
    cmd: Any,
    original: Path,
    candidate: Path,
    *,
    timeout_s: float,
) -> JudgeOutcome:
    """Fail pairs whose candidate is copy 1, pass everything else."""
    if "copy1" in candidate.name:
        payload = verdict(
            passed=False,
            failures=[
                {"code": "audio_fingerprint_match", "message": "audio matched"},
                {"code": "video_fingerprint_match", "message": "video matched"},
            ],
        )
        return outcome(payload)
    return outcome(verdict(passed=True))


def _render_report(tmp_path: Path) -> dict[str, Any]:
    """Run a one-video, three-copy render-mode baseline with failing copy 1."""
    corpus_manifest = manifest(tmp_path, [("voice", "clip.mp4")])
    report = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=3,
        renderer=renderer,
        judge=_copy1_judge,
    )
    return report


def test_render_mode_builds_pairs_aggregates_and_report(tmp_path: Path) -> None:
    """Three copies yield original_vs_copy and copy_vs_copy items with aggregates."""
    report = _render_report(tmp_path)
    items = report["items"]
    assert report["schema_version"] == 1
    assert report["ok"] is True
    assert report["judge_version"] == JUDGE_VERSION
    assert len(items) == 6
    kinds = [item["kind"] for item in items]
    assert kinds.count("original_vs_copy") == 3
    assert kinds.count("copy_vs_copy") == 3
    for item in items:
        assert item["profile_id"] == "calib/audio-1"
        assert item["category"] == "voice"
        assert item["verdict"]["judge_version"] == JUDGE_VERSION
        assert item["verdict"]["exit_code"] == 0
        if item["kind"] == "copy_vs_copy":
            assert item["copy_index"] != item["candidate_copy_index"]
    assert report["totals"] == {
        "comparisons": 6,
        "passed": 4,
        "failed": 2,
        "unverified": 0,
        "judge_errors": 0,
        "render_errors": 0,
        "qc_passed": 6,
        "qc_failed": 0,
    }
    assert report["aggregates"]["failure_codes"] == {
        "audio_fingerprint_match": 2,
        "video_fingerprint_match": 2,
    }
    assert report["aggregates"]["by_profile"]["calib/audio-1"]["failed"] == 2
    assert report["aggregates"]["by_category"]["voice"]["comparisons"] == 6


def test_render_report_guard_timings_and_files(tmp_path: Path) -> None:
    """Report items keep guard and timings, and JSON/Markdown files are written."""
    report = _render_report(tmp_path)
    for item in report["items"]:
        assert item["qc_passed"] is True
        assert item["guard"]["qc_passed"] is True
        assert item["guard"]["checks"][0]["status"] == "pass"
        assert item["timings_ms"]["render"]["render"] == 10
        assert item["timings_ms"]["judge"] == 1.5
        assert item["judge"]["stdout"]
    output = tmp_path / "out"
    assert (output / "baseline.json").is_file()
    md = (output / "baseline.md").read_text(encoding="utf-8")
    assert "# Content ID baseline" in md
    assert "audio_fingerprint_match" in md
    stored = json.loads((output / "baseline.json").read_text(encoding="utf-8"))
    assert stored == json.loads(json.dumps(report))


def test_copies_one_category_filter_and_unverified_make_ok_false(tmp_path: Path) -> None:
    """Single copy skips copy_vs_copy and unavailable judge leaves ok false."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4"), ("music", "b.mp4")])
    unavailable = verdict(
        passed=None,
        available=False,
        checked=False,
        reason="ffmpeg_not_available",
    )
    report = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=1,
        category="music",
        renderer=renderer,
        judge=lambda *args, **kwargs: outcome(unavailable),
    )
    assert [item["video_id"] for item in report["items"]] == ["music/b"]
    assert all(item["kind"] == "original_vs_copy" for item in report["items"])
    assert len(report["items"]) == 1
    assert report["ok"] is False
    assert report["totals"]["unverified"] == 1
    assert report["totals"]["passed"] == 0
    assert report["unverified"][0]["status"] == "unverified"
    assert report["unverified"][0]["reason"] == "ffmpeg_not_available"


def test_judge_error_and_passed_null_are_not_passed(tmp_path: Path) -> None:
    """Judge errors and null passed verdicts are counted separately and fail ok."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    outcomes = iter(
        [
            outcome(verdict(passed=True), status="judge_error"),
            outcome({**verdict(passed=True), "passed": None}, status="unverified"),
            outcome(verdict(passed=True)),
        ]
    )
    report = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=2,
        renderer=renderer,
        judge=lambda *args, **kwargs: next(outcomes),
    )
    assert len(report["items"]) == 3
    assert report["ok"] is False
    assert report["totals"]["judge_errors"] == 1
    assert report["totals"]["unverified"] == 1
    assert report["totals"]["passed"] == 1


def test_judge_error_partial_failures_are_not_aggregated(tmp_path: Path) -> None:
    """Failures salvaged from a judge-error verdict do not enter failure codes."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    bad = verdict(
        passed=True,
        failures=[{"code": "video_fingerprint_match", "message": "contradiction"}],
    )
    report = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=1,
        renderer=renderer,
        judge=lambda *args, **kwargs: outcome(bad, status="judge_error"),
    )
    assert report["totals"]["judge_errors"] == 1
    assert report["totals"]["failed"] == 0
    assert report["aggregates"]["failure_codes"] == {}
    assert report["aggregates"]["by_profile"]["calib/audio-1"]["failure_codes"] == {}


def test_renders_dir_mode_is_read_only_and_deterministic(tmp_path: Path) -> None:
    """Renders-dir judges existing outputs without writing and stays byte-stable."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    approval_path = approvals(tmp_path, ["calib/audio-1"])
    renders = tmp_path / "sweep"
    renders.mkdir()
    items = [
        render_item(renders, "voice/a", "calib/audio-1", index, qc_passed=index == 0)
        for index in range(2)
    ]
    (renders / "report.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    before = sorted(str(path.relative_to(renders)) for path in renders.rglob("*"))

    def judge(*args: Any, **kwargs: Any) -> JudgeOutcome:
        return outcome(verdict(passed=True))

    reports = [
        run_baseline(
            corpus_manifest,
            tmp_path / "corpus",
            tmp_path / f"out{index}",
            approvals_path=approval_path,
            copies=2,
            renders_dir=renders,
            judge=judge,
        )
        for index in (1, 2)
    ]
    after = sorted(str(path.relative_to(renders)) for path in renders.rglob("*"))
    assert before == after
    report = reports[0]
    assert report["ok"] is True
    assert len(report["items"]) == 3
    assert report["totals"]["qc_passed"] == 2
    assert report["totals"]["qc_failed"] == 1
    assert (tmp_path / "out1" / "baseline.json").read_bytes() == (
        tmp_path / "out2" / "baseline.json"
    ).read_bytes()
    assert reports[1] == report


@pytest.mark.parametrize("bad_timeout", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_timeout_is_rejected(tmp_path: Path, bad_timeout: float) -> None:
    """NaN and infinite timeouts fail before rendering with invalid_timeout."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    with pytest.raises(Exception) as excinfo:
        run_baseline(
            corpus_manifest,
            tmp_path / "corpus",
            tmp_path / "out",
            approvals_path=approvals(tmp_path, ["calib/audio-1"]),
            timeout_s=bad_timeout,
        )
    assert getattr(excinfo.value, "code", None) == "invalid_timeout"
