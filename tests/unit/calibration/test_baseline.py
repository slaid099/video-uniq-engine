"""Unit tests for Content ID baseline orchestration, verdicts and reports."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.baseline import run_baseline
from video_uniq_engine.calibration.baseline_judge import (
    JudgeOutcome,
    parse_judge_command,
    parse_verdict,
    run_judge,
)
from video_uniq_engine.calibration.cli import main as calibration_main
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.calibration.models import CorpusEntry, CorpusManifest
from video_uniq_engine.schemas.job.models import RenderRequest

_SHA = "0" * 64
_JUDGE_VERSION = "2026-12-21.1"


def _manifest(tmp_path: Path, names: list[tuple[str, str]]) -> CorpusManifest:
    """Create tiny corpus files under ``corpus/`` and return a valid manifest."""
    corpus = tmp_path / "corpus"
    entries: list[CorpusEntry] = []
    for category, name in names:
        path = corpus / "videos" / category / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(f"video-bytes-{name}".encode())
        entries.append(
            CorpusEntry(
                id=f"{category}/{Path(name).stem}",
                path=f"videos/{category}/{name}",
                category=category,
                has_text=True,
                duration_s=3.0,
                width=320,
                height=240,
                fps=30.0,
                audio=True,
                bytes=path.stat().st_size,
                sha256=_SHA,
            )
        )
    return CorpusManifest(schema_version=1, entries=tuple(entries))


def _approvals(tmp_path: Path, ids: list[str]) -> Path:
    """Write an approvals document and return its path."""
    path = tmp_path / "approvals.json"
    path.write_text(json.dumps({"approved_profile_ids": ids}), encoding="utf-8")
    return path


def _renderer(request: RenderRequest) -> int:
    """Fake renderer writing a completed result with QC and timings."""
    request.output.write_bytes(f"rendered:{request.output.name}".encode())
    request.result.write_text(
        json.dumps(
            {
                "status": "completed",
                "qc": {
                    "passed": True,
                    "checks": [
                        {"name": "duration", "status": "pass", "details": "ok", "reason": None}
                    ],
                },
                "timings_ms": {"probe": 1, "render": 10, "qc": 2, "total": 13},
            }
        ),
        encoding="utf-8",
    )
    return 0


def _verdict(
    *,
    passed: bool | None,
    failures: list[dict[str, str]] | None = None,
    available: bool = True,
    checked: bool = True,
    judge_version: str = _JUDGE_VERSION,
    reason: str | None = None,
) -> dict[str, Any]:
    """Build a valid judge verdict payload."""
    return {
        "schema_version": 1,
        "judge_version": judge_version,
        "available": available,
        "checked": checked,
        "passed": passed,
        "failures": failures or [],
        "reason": reason,
    }


def _outcome(verdict: dict[str, Any] | None, *, status: str | None = None) -> JudgeOutcome:
    """Wrap a verdict payload into a JudgeOutcome."""
    if status is None:
        if verdict is None:
            status = "judge_error"
        elif not verdict["available"] or not verdict["checked"] or verdict["passed"] is None:
            status = "unverified"
        elif verdict["passed"]:
            status = "passed"
        else:
            status = "failed"
    return JudgeOutcome(
        status=status,
        exit_code=0 if verdict is not None else 2,
        verdict=verdict,
        error=None if verdict is not None else "judge error",
        stdout=json.dumps(verdict) if verdict is not None else "",
        stderr="",
        timings_ms=1.5,
    )


def test_parse_verdict_accepts_passed_and_failed_and_rejects_malformed() -> None:
    """Strict verdict parsing covers pass, failures, unavailable and malformed input."""
    passed, error, code = parse_verdict(json.dumps(_verdict(passed=True)))
    assert error is None and code is None
    assert passed is not None and passed["passed"] is True

    failures = [
        {"code": "video_fingerprint_match", "message": "video matched"},
        {"code": "audio_fingerprint_match", "message": "audio matched"},
    ]
    failed, error, _ = parse_verdict(json.dumps(_verdict(passed=False, failures=failures)))
    assert error is None and failed is not None
    assert [failure["code"] for failure in failed["failures"]] == [
        "video_fingerprint_match",
        "audio_fingerprint_match",
    ]

    unavailable = _verdict(
        passed=None,
        available=False,
        checked=False,
        reason="ffmpeg_not_available",
    )
    parsed, error, _ = parse_verdict(json.dumps(unavailable))
    assert error is None and parsed is not None
    assert parsed["available"] is False and parsed["passed"] is None

    missing = dict(_verdict(passed=True))
    missing.pop("judge_version")
    assert parse_verdict(json.dumps(missing))[0] is None
    wrong_schema = {**_verdict(passed=True), "schema_version": 2}
    assert parse_verdict(json.dumps(wrong_schema))[0] is None
    inconsistent = json.dumps(_verdict(passed=False, failures=[]))
    assert parse_verdict(inconsistent)[0] is None
    contradictory = json.dumps(
        _verdict(passed=True, failures=[{"code": "video_fingerprint_match", "message": "m"}])
    )
    assert parse_verdict(contradictory)[0] is None
    for raw in ("", "not json", "[]", "{} extra", '{"schema_version": 1}'):
        verdict, diagnostic, _ = parse_verdict(raw)
        assert verdict is None and diagnostic
    assert parse_judge_command("content-id") == ["content-id"]
    assert parse_judge_command("python -m content_id") == ["python", "-m", "content_id"]
    with pytest.raises(ValueError):
        parse_judge_command("  ")


def test_run_judge_exit_codes_invalid_json_unavailable_and_timeout(tmp_path: Path) -> None:
    """Judge executable failures map to judge_error, unavailable verdicts to unverified."""
    script = tmp_path / "judge.py"
    script.write_text(
        "import json, os, sys, time\n"
        "mode = os.environ.get('JUDGE_MODE', 'pass')\n"
        "if mode == 'sleep':\n"
        "    time.sleep(5)\n"
        "if mode == 'exit1':\n"
        "    sys.exit(1)\n"
        "if mode == 'exit2':\n"
        "    sys.exit(2)\n"
        "if mode == 'garbage':\n"
        "    print('prefix ' + json.dumps({'schema_version': 1}))\n"
        "    sys.exit(0)\n"
        "payload = json.loads(os.environ['JUDGE_PAYLOAD'])\n"
        "print(json.dumps(payload))\n",
        encoding="utf-8",
    )
    original = tmp_path / "original.mp4"
    candidate = tmp_path / "candidate.mp4"
    original.write_bytes(b"a")
    candidate.write_bytes(b"b")
    cmd = [sys.executable, str(script)]

    passed_payload = json.dumps(_verdict(passed=True))
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setenv("JUDGE_MODE", "pass")
        monkeypatch.setenv("JUDGE_PAYLOAD", passed_payload)
        outcome = run_judge(cmd, original, candidate, timeout_s=5.0)
        assert outcome.status == "passed"
        assert outcome.verdict is not None
        assert outcome.verdict["judge_version"] == _JUDGE_VERSION

        unavailable = _verdict(
            passed=None,
            available=False,
            checked=False,
            reason="ffmpeg_not_available",
        )
        monkeypatch.setenv("JUDGE_PAYLOAD", json.dumps(unavailable))
        outcome = run_judge(cmd, original, candidate, timeout_s=5.0)
        assert outcome.status == "unverified"
        assert outcome.verdict is not None
        assert outcome.verdict["reason"] == "ffmpeg_not_available"

        for mode in ("exit1", "exit2", "garbage"):
            monkeypatch.setenv("JUDGE_MODE", mode)
            outcome = run_judge(cmd, original, candidate, timeout_s=5.0)
            assert outcome.status == "judge_error", mode
            assert outcome.error
        monkeypatch.setenv("JUDGE_MODE", "sleep")
        outcome = run_judge(cmd, original, candidate, timeout_s=0.2)
        assert outcome.status == "judge_error"
        assert outcome.exit_code is None

        outcome = run_judge([str(tmp_path / "missing-judge")], original, candidate, timeout_s=1.0)
        assert outcome.status == "judge_error"
        assert "could not be started" in str(outcome.error)
    finally:
        monkeypatch.undo()


def test_render_mode_builds_pairs_aggregates_and_writes_report(tmp_path: Path) -> None:
    """Three copies yield original_vs_copy and copy_vs_copy items with guard and timings."""
    manifest = _manifest(tmp_path, [("voice", "clip.mp4")])
    approvals = _approvals(tmp_path, ["calib/audio-1"])
    output = tmp_path / "out"
    calls: list[tuple[str, str]] = []

    def judge(cmd: Any, original: Path, candidate: Path, *, timeout_s: float) -> JudgeOutcome:
        calls.append((original.name, candidate.name))
        if "copy1" in candidate.name:
            verdict = _verdict(
                passed=False,
                failures=[
                    {"code": "audio_fingerprint_match", "message": "audio matched"},
                    {"code": "video_fingerprint_match", "message": "video matched"},
                ],
            )
            return _outcome(verdict)
        return _outcome(_verdict(passed=True))

    report = run_baseline(
        manifest,
        tmp_path / "corpus",
        output,
        approvals_path=approvals,
        copies=3,
        renderer=_renderer,
        judge=judge,
    )
    items = report["items"]
    assert report["schema_version"] == 1
    assert report["ok"] is True
    assert report["judge_version"] == _JUDGE_VERSION
    assert len(items) == 6
    kinds = [item["kind"] for item in items]
    assert kinds.count("original_vs_copy") == 3
    assert kinds.count("copy_vs_copy") == 3
    for item in items:
        assert item["profile_id"] == "calib/audio-1"
        assert item["category"] == "voice"
        assert item["guard"]["qc_passed"] is True
        assert item["guard"]["checks"][0]["status"] == "pass"
        assert item["timings_ms"]["render"]["render"] == 10
        assert item["timings_ms"]["judge"] == 1.5
        assert item["verdict"]["judge_version"] == _JUDGE_VERSION
        if item["kind"] == "copy_vs_copy":
            assert item["copy_index"] != item["candidate_copy_index"]
        assert item["verdict"]["exit_code"] == 0
        assert item["judge"]["stdout"]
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
    assert (output / "baseline.json").is_file()
    md = (output / "baseline.md").read_text(encoding="utf-8")
    assert "# Content ID baseline" in md
    assert "audio_fingerprint_match" in md
    stored = json.loads((output / "baseline.json").read_text(encoding="utf-8"))
    assert stored == json.loads(json.dumps(report))
    assert len(calls) == 6


def test_copies_one_category_filter_and_unverified_make_ok_false(tmp_path: Path) -> None:
    """Single copy skips copy_vs_copy, category filters videos and unavailable judge fails ok."""
    manifest = _manifest(tmp_path, [("voice", "a.mp4"), ("music", "b.mp4")])
    approvals = _approvals(tmp_path, ["calib/audio-1"])
    output = tmp_path / "out"
    unavailable = _verdict(
        passed=None,
        available=False,
        checked=False,
        reason="ffmpeg_not_available",
    )

    report = run_baseline(
        manifest,
        tmp_path / "corpus",
        output,
        approvals_path=approvals,
        copies=1,
        category="music",
        renderer=_renderer,
        judge=lambda *args, **kwargs: _outcome(unavailable),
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
    manifest = _manifest(tmp_path, [("voice", "a.mp4")])
    approvals = _approvals(tmp_path, ["calib/audio-1"])
    output = tmp_path / "out"
    outcomes = iter(
        [
            _outcome(_verdict(passed=True), status="judge_error"),
            _outcome(
                {
                    **_verdict(passed=True),
                    "passed": None,
                },
                status="unverified",
            ),
            _outcome(_verdict(passed=True)),
        ]
    )
    report = run_baseline(
        manifest,
        tmp_path / "corpus",
        output,
        approvals_path=approvals,
        copies=2,
        renderer=_renderer,
        judge=lambda *args, **kwargs: next(outcomes),
    )
    assert len(report["items"]) == 3
    assert report["ok"] is False
    assert report["totals"]["judge_errors"] == 1
    assert report["totals"]["unverified"] == 1
    assert report["totals"]["passed"] == 1


def test_renders_dir_mode_is_read_only_and_deterministic(tmp_path: Path) -> None:
    """Renders-dir judges existing sweep outputs without writing to it."""
    manifest = _manifest(tmp_path, [("voice", "a.mp4")])
    approvals = _approvals(tmp_path, ["calib/audio-1"])
    renders = tmp_path / "sweep"
    (renders / "outputs").mkdir(parents=True)
    (renders / "results").mkdir()
    items = []
    for copy_index in range(2):
        output_rel = f"outputs/a-{copy_index}.mp4"
        result_rel = f"results/a-{copy_index}.json"
        (renders / output_rel).write_bytes(b"rendered")
        (renders / result_rel).write_text(
            json.dumps(
                {
                    "status": "completed",
                    "qc": {"passed": copy_index == 0, "checks": []},
                    "timings_ms": {"probe": 1, "render": 5, "qc": 1, "total": 7},
                }
            ),
            encoding="utf-8",
        )
        items.append(
            {
                "video_id": "voice/a",
                "profile": "calib/audio-1",
                "copy_index": copy_index,
                "attempt": 0,
                "output": output_rel,
                "result": result_rel,
            }
        )
    (renders / "report.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    before = sorted(str(path.relative_to(renders)) for path in renders.rglob("*"))

    def original_judge(*args: Any, **kwargs: Any) -> JudgeOutcome:
        return _outcome(_verdict(passed=True))

    out_one = tmp_path / "out1"
    out_two = tmp_path / "out2"
    report_one = run_baseline(
        manifest,
        tmp_path / "corpus",
        out_one,
        approvals_path=approvals,
        copies=2,
        renders_dir=renders,
        judge=original_judge,
    )
    report_two = run_baseline(
        manifest,
        tmp_path / "corpus",
        out_two,
        approvals_path=approvals,
        copies=2,
        renders_dir=renders,
        judge=original_judge,
    )
    after = sorted(str(path.relative_to(renders)) for path in renders.rglob("*"))
    assert before == after
    assert report_one["ok"] is True
    assert len(report_one["items"]) == 3
    assert report_one["totals"]["qc_passed"] == 2
    assert report_one["totals"]["qc_failed"] == 1
    assert (out_one / "baseline.json").read_bytes() == (out_two / "baseline.json").read_bytes()
    assert report_two == report_one


def test_validation_errors_and_non_empty_output_dir(tmp_path: Path) -> None:
    """Invalid selections, empty categories and non-empty output dirs fail early."""
    manifest = _manifest(tmp_path, [("voice", "a.mp4")])
    approvals = _approvals(tmp_path, ["calib/audio-1", "calib/audio-2"])
    corpus = tmp_path / "corpus"

    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            corpus,
            tmp_path / "out",
            approvals_path=approvals,
            copies=0,
        )
    assert excinfo.value.code == "invalid_copies"

    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            corpus,
            tmp_path / "out",
            approvals_path=approvals,
            profiles=["calib/audio-1", "calib/audio-1"],
        )
    assert excinfo.value.code == "invalid_profiles"

    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            corpus,
            tmp_path / "out",
            approvals_path=approvals,
            profiles=["calib/unknown"],
        )
    assert excinfo.value.code == "unknown_profile"

    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            corpus,
            tmp_path / "out",
            approvals_path=tmp_path / "missing.json",
        )
    assert excinfo.value.code == "approvals_not_found"

    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            corpus,
            tmp_path / "out",
            approvals_path=approvals,
            category="music",
        )
    assert excinfo.value.code == "empty_corpus"

    non_empty = tmp_path / "non-empty"
    non_empty.mkdir()
    (non_empty / "keep.txt").write_text("x", encoding="utf-8")
    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            corpus,
            non_empty,
            approvals_path=approvals,
            renderer=_renderer,
            judge=lambda *args, **kwargs: _outcome(_verdict(passed=True)),
        )
    assert excinfo.value.code == "output_dir_not_empty"

    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            corpus,
            tmp_path / "same",
            approvals_path=approvals,
            renders_dir=tmp_path / "same",
        )
    assert excinfo.value.code == "output_dir_conflict"


def test_renders_dir_validation_errors(tmp_path: Path) -> None:
    """Missing files or unknown profile/video in renders-dir fail before judging."""
    manifest = _manifest(tmp_path, [("voice", "a.mp4")])
    approvals = _approvals(tmp_path, ["calib/audio-1"])
    renders = tmp_path / "sweep"
    renders.mkdir()

    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            tmp_path / "corpus",
            tmp_path / "out",
            approvals_path=approvals,
            renders_dir=renders,
        )
    assert excinfo.value.code == "renders_invalid"

    (renders / "report.json").write_text(
        json.dumps(
            {
                "items": [
                    {
                        "video_id": "voice/a",
                        "profile_id": "calib/audio-1",
                        "output": "outputs/missing.mp4",
                        "result": "results/missing.json",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            tmp_path / "corpus",
            tmp_path / "out2",
            approvals_path=approvals,
            renders_dir=renders,
        )
    assert excinfo.value.code == "renders_invalid"

    (renders / "report.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            manifest,
            tmp_path / "corpus",
            tmp_path / "out3",
            approvals_path=approvals,
            renders_dir=renders,
        )
    assert excinfo.value.code == "renders_invalid"


def test_cli_reports_json_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """CLI baseline returns JSON EngineError with exit code 1 before rendering."""
    manifest = _manifest(tmp_path, [("voice", "a.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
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
            str(_approvals(tmp_path, ["calib/audio-1"])),
        ]
    )
    summary = json.loads(capsys.readouterr().out)
    assert code == 1
    assert summary["ok"] is False
    assert summary["error"]["code"] == "output_dir_not_empty"
