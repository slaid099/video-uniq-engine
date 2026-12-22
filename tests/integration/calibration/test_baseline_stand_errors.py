"""Integration tests: fake judge failure modes and render-mode subprocess seam."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.integration.calibration.baseline_stand_support import (
    approvals,
    fake_judge,
    manifest,
    sweep_renders,
)

from video_uniq_engine.calibration.baseline import run_baseline
from video_uniq_engine.calibration.cli import main
from video_uniq_engine.schemas.job.models import RenderRequest

pytestmark = pytest.mark.integration


def _run_cli_baseline(
    tmp_path: Path,
    manifest_path: Path,
    renders: Path,
    judge_cmd: str,
    output: Path,
    copies: str,
) -> int:
    """Invoke the baseline CLI against a renders-dir."""
    return main(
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
            copies,
            "--renders-dir",
            str(renders),
            "--judge-cmd",
            judge_cmd,
        ]
    )


def test_baseline_cli_unavailable_and_exit2_produce_ok_false(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Unavailable ffmpeg yields unverified; exit 2 yields judge_error, both ok=false."""
    corpus_manifest, _corpus = manifest(tmp_path, [("voice", "a.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(corpus_manifest.model_dump_json(), encoding="utf-8")
    renders = sweep_renders(tmp_path, copies=1)
    judge_cmd = fake_judge(tmp_path)
    for mode, expected in (("unavailable", "unverified"), ("exit2", "judge_error")):
        monkeypatch.setenv("JUDGE_MODE", mode)
        output = tmp_path / f"out-{mode}"
        code = _run_cli_baseline(tmp_path, manifest_path, renders, judge_cmd, output, "1")
        summary = json.loads(capsys.readouterr().out)
        assert code == 0
        assert summary["ok"] is False
        report = json.loads((output / "baseline.json").read_text(encoding="utf-8"))
        assert report["ok"] is False
        assert report["items"][0]["verdict"]["status"] == expected
        assert report["unverified"][0]["status"] == expected
        if mode == "unavailable":
            assert report["totals"]["unverified"] == 1
            assert report["totals"]["judge_errors"] == 0
            assert report["items"][0]["verdict"]["reason"] == "ffmpeg_not_available"
            assert report["items"][0]["verdict"]["passed"] is None
        else:
            assert report["totals"]["judge_errors"] == 1
            assert report["items"][0]["verdict"]["exit_code"] == 2


def _renderer(request: RenderRequest) -> int:
    """Fake renderer writing a failed-QC result with timings."""
    request.output.write_bytes(b"rendered")
    request.result.write_text(
        json.dumps(
            {
                "status": "completed",
                "qc": {"passed": False, "checks": [{"name": "black_frames", "status": "fail"}]},
                "timings_ms": {"probe": 1, "render": 7, "qc": 2, "total": 10},
            }
        ),
        encoding="utf-8",
    )
    return 0


def test_render_mode_with_fake_judge_and_mixed_versions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Render mode runs the subprocess seam and records mixed judge versions."""
    corpus_manifest, corpus = manifest(tmp_path, [("voice", "a.mp4")])
    judge_cmd = fake_judge(tmp_path)
    monkeypatch.setenv("JUDGE_MODE", "mixed")
    report: dict[str, Any] = run_baseline(
        corpus_manifest,
        corpus,
        tmp_path / "out",
        approvals_path=approvals(tmp_path),
        copies=2,
        judge_cmd=judge_cmd,
        timeout_s=10.0,
        renderer=_renderer,
    )
    assert len(report["items"]) == 3
    assert report["ok"] is True
    assert report["judge"]["mixed_judge_versions"] is True
    assert report["judge_version"] is None
    assert report["judge"]["judge_versions"] == ["2026-12-21.1", "2026-12-21.2"]
    assert report["totals"]["qc_passed"] == 0
    assert report["totals"]["qc_failed"] == 3
    assert all(item["verdict"]["passed"] is True for item in report["items"])
