"""Unit tests for baseline renders-dir loading, sweep compatibility and safety."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.unit.calibration.baseline_support import (
    approvals,
    manifest,
    outcome,
    render_item,
    renderer,
    verdict,
)

from video_uniq_engine.calibration.baseline import run_baseline
from video_uniq_engine.calibration.baseline_judge import JudgeOutcome
from video_uniq_engine.calibration.cli import main as calibration_main
from video_uniq_engine.exceptions import EngineError


def _passing_judge(*args: Any, **kwargs: Any) -> JudgeOutcome:
    """Return a passed verdict for any comparison."""
    return outcome(verdict(passed=True))


def _sweep_item(
    renders: Path,
    video_id: str,
    profile: str,
    attempt: int,
) -> dict[str, Any]:
    """Create one item in the real sweep report format."""
    item = render_item(renders, video_id, profile, attempt, profile_key="profile")
    item.pop("copy_index")
    item["attempt"] = attempt
    item["case_id"] = "smoke"
    item["status"] = "ok"
    return item


def test_renders_dir_accepts_real_sweep_report_format(tmp_path: Path) -> None:
    """A sweep report with calibration/<case>-<digest> profiles is accepted."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    renders = tmp_path / "sweep"
    renders.mkdir()
    profile = "calibration/smoke-noise-grain-abc123"
    items = [_sweep_item(renders, "voice/a", profile, attempt) for attempt in range(2)]
    report = {
        "ok": True,
        "items": items,
        "failures": [],
        "cases": [{"id": "smoke-noise-grain"}],
    }
    (renders / "report.json").write_text(json.dumps(report), encoding="utf-8")
    result = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=2,
        renders_dir=renders,
        judge=_passing_judge,
    )
    assert result["ok"] is True
    assert result["filters"]["profiles"] == [profile]
    assert len(result["items"]) == 3
    assert {item["profile_id"] for item in result["items"]} == {profile}
    assert result["errors"] == []


def test_renders_dir_partial_reports_set_ok_false(tmp_path: Path) -> None:
    """Missing approved profiles, videos or copies make the baseline incomplete."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4"), ("music", "b.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    items = [render_item(renders, "voice/a", "calib/a", 0)]
    (renders / "report.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    report = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/a", "calib/b"]),
        copies=2,
        renders_dir=renders,
        judge=_passing_judge,
    )
    assert report["ok"] is False
    missing = [error for error in report["errors"] if error["code"] == "missing_renders"]
    assert missing
    assert any(error["profile_id"] == "calib/b" for error in missing)
    assert any(error["video_id"] == "music/b" for error in missing)
    assert any(
        error["profile_id"] == "calib/a" and error["video_id"] == "voice/a" for error in missing
    )


def test_renders_dir_considers_sweep_failures(tmp_path: Path) -> None:
    """Source sweep failures are carried into errors and make ok false."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    profile = "calibration/case-digest"
    items = [render_item(renders, "voice/a", profile, 0, profile_key="profile")]
    report = {
        "ok": False,
        "items": items,
        "failures": [
            {
                "video_id": "voice/a",
                "profile": profile,
                "attempt": 1,
                "step": "render",
                "error": {"code": "render_failed", "message": "boom"},
            }
        ],
    }
    (renders / "report.json").write_text(json.dumps(report), encoding="utf-8")
    result = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=1,
        renders_dir=renders,
        judge=_passing_judge,
    )
    assert result["ok"] is False
    assert any(error["code"] == "render_failed" for error in result["errors"])
    assert result["totals"]["render_errors"] == len(result["errors"])


@pytest.mark.parametrize("field", ["output", "result"])
@pytest.mark.parametrize("path_value", ["/etc/passwd", "../outside.json"])
def test_renders_dir_rejects_absolute_and_parent_paths(
    tmp_path: Path,
    field: str,
    path_value: str,
) -> None:
    """Absolute and parent-escaping output/result paths are rejected."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    item = render_item(renders, "voice/a", "calib/a", 0)
    item[field] = path_value
    (renders / "report.json").write_text(json.dumps({"items": [item]}), encoding="utf-8")
    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            corpus_manifest,
            tmp_path / "corpus",
            tmp_path / "out",
            approvals_path=approvals(tmp_path, ["calib/a"]),
            copies=1,
            renders_dir=renders,
            judge=_passing_judge,
        )
    assert excinfo.value.code == "renders_invalid"


@pytest.mark.parametrize("field", ["output", "result"])
def test_renders_dir_rejects_symlink_escape(tmp_path: Path, field: str) -> None:
    """Symlinks resolving outside renders-dir are rejected for both paths."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    item = render_item(renders, "voice/a", "calib/a", 0)
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"secret")
    link_dir = renders / ("outputs" if field == "output" else "results")
    link = link_dir / "escape.bin"
    link.symlink_to(outside)
    item[field] = str(link.relative_to(renders))
    (renders / "report.json").write_text(json.dumps({"items": [item]}), encoding="utf-8")
    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            corpus_manifest,
            tmp_path / "corpus",
            tmp_path / "out",
            approvals_path=approvals(tmp_path, ["calib/a"]),
            copies=1,
            renders_dir=renders,
            judge=_passing_judge,
        )
    assert excinfo.value.code == "renders_invalid"


def test_renders_dir_rejects_non_utf8_report_with_json_cli_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Non-UTF-8 report.json becomes renders_invalid and a JSON CLI error."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(corpus_manifest.model_dump_json(), encoding="utf-8")
    renders = tmp_path / "renders"
    renders.mkdir()
    (renders / "report.json").write_bytes(b"\xff\xfe\x00")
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
            str(approvals(tmp_path, ["calib/a"])),
            "--renders-dir",
            str(renders),
        ]
    )
    summary = json.loads(capsys.readouterr().out)
    assert code == 1
    assert summary["ok"] is False
    assert summary["error"]["code"] == "renders_invalid"


def test_renders_dir_missing_and_invalid_reports_fail_before_judging(tmp_path: Path) -> None:
    """Missing report, missing files and malformed JSON fail before judging."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    approval_path = approvals(tmp_path, ["calib/a"])
    renders = tmp_path / "renders"
    renders.mkdir()

    def run(renders_dir: Path, out_name: str) -> None:
        run_baseline(
            corpus_manifest,
            tmp_path / "corpus",
            tmp_path / out_name,
            approvals_path=approval_path,
            copies=1,
            renders_dir=renders_dir,
            judge=_passing_judge,
        )

    with pytest.raises(EngineError) as excinfo:
        run(renders, "o1")
    assert excinfo.value.code == "renders_invalid"
    item = render_item(renders, "voice/a", "calib/a", 0)
    item["output"] = "outputs/missing.mp4"
    (renders / "report.json").write_text(json.dumps({"items": [item]}), encoding="utf-8")
    with pytest.raises(EngineError) as excinfo:
        run(renders, "o2")
    assert excinfo.value.code == "renders_invalid"
    (renders / "report.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(EngineError) as excinfo:
        run(renders, "o3")
    assert excinfo.value.code == "renders_invalid"


def test_render_mode_passes_absolute_overlay_manifest_to_every_copy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Baseline render mode resolves and forwards the manifest to each copy."""
    monkeypatch.chdir(tmp_path)
    corpus = tmp_path / "corpus"
    video = corpus / "videos" / "voice" / "a.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"fake")
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    (tmp_path / "overlay.json").write_text(
        '{"schema_version": 1, "overlays": []}',
        encoding="utf-8",
    )
    seen: list[Path | None] = []

    def recording_renderer(request: Any) -> Any:
        seen.append(request.overlay_manifest)
        return renderer(request)

    result = run_baseline(
        corpus_manifest,
        corpus,
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/a"]),
        copies=2,
        overlay_manifest=Path("overlay.json"),
        renderer=recording_renderer,
        judge=_passing_judge,
    )
    assert result["ok"] is True
    assert seen == [(tmp_path / "overlay.json").resolve()] * 2


def test_renders_dir_ignores_overlay_manifest(
    tmp_path: Path,
) -> None:
    """Renders-dir mode reads existing renders and does not invoke a renderer."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    item = render_item(renders, "voice/a", "calib/a", 0)
    (renders / "report.json").write_text(json.dumps({"items": [item]}), encoding="utf-8")
    overlay = tmp_path / "overlay.json"
    overlay.write_text('{"schema_version": 1, "overlays": []}', encoding="utf-8")
    result = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/a"]),
        copies=1,
        renders_dir=renders,
        overlay_manifest=overlay,
        judge=_passing_judge,
    )
    assert result["ok"] is True


def test_baseline_cli_passes_overlay_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The baseline CLI forwards --overlay-manifest to run_baseline."""
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        manifest(tmp_path, [("voice", "a.mp4")]).model_dump_json(),
        encoding="utf-8",
    )
    overlay = tmp_path / "overlay.json"
    captured: dict[str, Any] = {}

    def fake_run(*args: Any, **kwargs: Any) -> dict[str, Any]:
        captured.update(kwargs)
        raise EngineError("stop", "stop")

    monkeypatch.setattr("video_uniq_engine.calibration.cli.run_baseline", fake_run)
    code = calibration_main(
        [
            "baseline",
            "--manifest",
            str(manifest_path),
            "--corpus-dir",
            str(tmp_path / "corpus"),
            "--output-dir",
            str(tmp_path / "out"),
            "--overlay-manifest",
            str(overlay),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["error"]["code"] == "stop"
    assert captured["overlay_manifest"] == overlay


def test_render_mode_deletes_an_oversize_output_and_fails(tmp_path: Path) -> None:
    """A render above ``min(M, 2*S)`` leaves no artifact and fails the run."""
    corpus_manifest = manifest(tmp_path, [("voice", "clip.mp4")])

    def heavy_renderer(request: Any) -> int:
        request.output.write_bytes(b"x" * 100)
        request.result.write_text(
            json.dumps({"status": "completed", "timings_ms": {"total": 1}}),
            encoding="utf-8",
        )
        return 0

    report = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=1,
        renderer=heavy_renderer,
        judge=_passing_judge,
    )

    assert report["ok"] is False
    assert report["totals"]["render_errors"] == 1
    error = report["errors"][0]
    assert error["stage"] == "render"
    assert error["video_id"] == "voice/clip"
    assert error["attempt"] == 0
    assert error["code"] == "output_too_large"
    assert "actual 100 B" in error["message"]
    assert "limit 40 B" in error["message"]
    assert list((tmp_path / "out" / "outputs").rglob("*.mp4")) == []


def test_render_mode_forwards_only_an_explicit_cap(tmp_path: Path) -> None:
    """The default cap stays implicit; an explicit one reaches every request."""
    corpus_manifest = manifest(tmp_path, [("voice", "clip.mp4")])
    seen: list[Any] = []

    def recording(request: Any) -> int:
        seen.append(request)
        return renderer(request)

    run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out-default",
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=1,
        renderer=recording,
        judge=_passing_judge,
    )
    run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out-explicit",
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=1,
        max_output_bytes=5000,
        renderer=recording,
        judge=_passing_judge,
    )

    assert seen[0].max_output_bytes_source == "default"
    assert "max_output_bytes" not in seen[0].model_fields_set
    assert seen[1].max_output_bytes == 5000
    assert seen[1].max_output_bytes_source == "external"


def test_renders_dir_keeps_oversize_files_and_excludes_them(tmp_path: Path) -> None:
    """The read-only renders loader excludes an oversize artifact without deleting it."""
    corpus_manifest = manifest(tmp_path, [("voice", "clip.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    profile = "calibration/smoke-noise-grain-abc123"
    item = _sweep_item(renders, "voice/clip", profile, 0)
    report_payload = {
        "ok": True,
        "items": [item],
        "failures": [],
        "cases": [{"id": "smoke-noise-grain"}],
    }
    (renders / "report.json").write_text(json.dumps(report_payload), encoding="utf-8")
    output_path = next((renders / "outputs").glob("*.mp4"))
    output_path.write_bytes(b"x" * 1000)

    report = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, [profile]),
        copies=1,
        renders_dir=renders,
        judge=_passing_judge,
    )

    assert output_path.exists()
    assert output_path.read_bytes() == b"x" * 1000
    assert report["ok"] is False
    size_error = next(error for error in report["errors"] if error["code"] == "output_too_large")
    assert size_error["stage"] == "renders"
    assert size_error["attempt"] == 0
    assert "actual 1000 B" in size_error["message"]
    assert report["items"] == []
