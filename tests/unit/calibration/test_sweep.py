"""Unit tests for calibration sweep orchestration, reports and failures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.cli import main as calibration_main
from video_uniq_engine.calibration.evidence import safe_segment
from video_uniq_engine.calibration.sweep import run_sweep
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.calibration.models import (
    CalibrationCase,
    CorpusEntry,
    CorpusManifest,
)
from video_uniq_engine.schemas.job.models import RenderRequest
from video_uniq_engine.utils import ffmpeg

_SHA = "0" * 64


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


def _case(case_id: str = "grain", attempts: tuple[int, ...] = (0,)) -> CalibrationCase:
    """Build one valid noise-grain calibration case."""
    return CalibrationCase.model_validate(
        {
            "id": case_id,
            "effects": [
                {
                    "name": "noise_grain",
                    "params": {
                        "noise_grain_probability_min": 0.05,
                        "noise_grain_probability_max": 0.1,
                        "noise_grain_min": 1,
                        "noise_grain_max": 2,
                    },
                }
            ],
            "attempts": list(attempts),
        }
    )


def _good_renderer(request: RenderRequest) -> int:
    """Fake renderer that writes a completed result and a dummy output."""
    request.output.write_bytes(b"rendered")
    request.result.write_text(
        json.dumps({"status": "completed", "seed": 42}),
        encoding="utf-8",
    )
    return 0


def _good_measure(source: Path, output: Path) -> dict[str, Any]:
    """Fake measurer returning all stand metric families."""
    ssim = 0.95 if "good" in source.name or "video" in source.name else 0.85
    return {
        "ssim": {"status": "ok", "value": ssim},
        "psnr": {"status": "ok", "value": 41.0},
        "vmaf": {"status": "skip", "reason": "vmaf_unavailable"},
        "faces": {
            "status": "ok",
            "no_faces": False,
            "source_faces": 1,
            "output_faces": 1,
            "source_mean_confidence": 0.9,
            "output_mean_confidence": 0.8,
            "crop_ssim_mean": 0.92,
            "crop_ssim_min": 0.9,
            "crop_psnr_mean": 35.0,
            "crop_psnr_min": 34.0,
        },
        "audio": {
            "status": "ok",
            "integrated_lufs": -18.0,
            "peak_dbfs": -1.0,
            "rms_dbfs": -20.0,
            "clipping": False,
            "silence": False,
        },
    }


def _good_sheet(
    source: Path,
    output: Path,
    png_path: Path,
    *,
    category: str,
    case_id: str,
    video_id: str,
    attempt: int,
) -> dict[str, Any]:
    """Fake contact-sheet builder writing a small PNG and cell map."""
    png_path.parent.mkdir(parents=True, exist_ok=True)
    png_path.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    return {
        "category": category,
        "case_id": case_id,
        "video_id": video_id,
        "attempt": attempt,
        "png": str(png_path),
        "cells": [
            {
                "row": 0,
                "column": 0,
                "kind": "source",
                "timestamp_s": 0.25,
                "video_path": str(source),
            },
            {
                "row": 0,
                "column": 1,
                "kind": "result",
                "timestamp_s": 0.25,
                "video_path": str(output),
            },
        ],
    }


def _run(
    tmp_path: Path,
    manifest: CorpusManifest,
    cases: list[CalibrationCase],
    *,
    output: Path | None = None,
    category: str | None = None,
    split: str | None = None,
    overlay_manifest: Path | None = None,
    renderer: Any = _good_renderer,
    measurer: Any = _good_measure,
    sheet_builder: Any = _good_sheet,
    preflight: Any = lambda: None,
) -> dict[str, Any]:
    """Invoke run_sweep with no-op preflight and injectable seams."""
    corpus = tmp_path / "corpus"
    target = output or tmp_path / "output"
    return run_sweep(
        manifest,
        corpus,
        cases,
        target,
        category=category,
        split=split,
        overlay_manifest=overlay_manifest,
        renderer=renderer,
        measurer=measurer,
        sheet_builder=sheet_builder,
        preflight=preflight,
    )


def test_sweep_writes_reports_contact_sheets_and_category_aggregates(tmp_path: Path) -> None:
    """A full sweep writes deterministic JSON/Markdown, sheets and aggregates."""
    manifest = _manifest(
        tmp_path,
        [
            ("voice", "good.mp4"),
            ("voice", "other.mp4"),
            ("music", "track.mp4"),
        ],
    )
    sheets: list[dict[str, Any]] = []

    def tracking_sheet(*args: Any, **kwargs: Any) -> dict[str, Any]:
        result = _good_sheet(*args, **kwargs)
        sheets.append(result)
        return result

    report = _run(
        tmp_path,
        manifest,
        [_case(attempts=(1, 0))],
        sheet_builder=tracking_sheet,
    )
    output = tmp_path / "output"

    assert report["ok"] is True
    assert report["filters"] == {"category": None, "split": None}
    assert report["corpus"] == {
        "manifest_entries": 3,
        "selected_entries": 3,
        "category": None,
    }
    assert report["totals"] == {"runs": 6, "successes": 6, "failures": 0}
    voice = report["aggregates"]["voice"]
    assert voice["runs"] == 4
    assert voice["successes"] == 4
    assert voice["failures"] == 0
    assert voice["metrics"]["ssim"]["count"] == 4
    assert voice["metrics"]["ssim"]["min"] == 0.85
    assert voice["metrics"]["ssim"]["worst"] == 0.85
    assert voice["metrics"]["ssim"]["max"] == 0.95
    assert voice["metrics"]["ssim"]["mean"] == pytest.approx(0.9)
    assert voice["metrics"]["psnr"]["count"] == 4
    assert "vmaf" not in voice["metrics"]
    assert set(voice["cases"]) == {"grain"}
    assert set(voice["videos"]) == {"voice/good", "voice/other"}
    assert report["aggregates"]["music"]["runs"] == 2
    assert json.loads((output / "report.json").read_text(encoding="utf-8")) == report
    markdown = (output / "report.md").read_text(encoding="utf-8")
    assert "# Calibration sweep report" in markdown
    assert "- Split: all" in markdown
    assert "### voice" in markdown
    assert "### music" in markdown
    assert "| ssim |" in markdown
    assert len(report["contact_sheets"]) == 6
    assert len(sheets) == 6
    index = json.loads((output / "contact_sheets" / "index.json").read_text(encoding="utf-8"))
    assert index["sheets"] == report["contact_sheets"]
    first_sheet = report["contact_sheets"][0]
    assert first_sheet["timestamps_s"] == [0.25]
    assert (output / first_sheet["png"]).is_file()
    assert json.loads((output / first_sheet["map"]).read_text(encoding="utf-8"))["cells"]
    assert (output / "failures").is_dir()


def test_sweep_filters_category_and_skips_other_entries(tmp_path: Path) -> None:
    """The category filter selects only matching corpus entries and aggregates."""
    manifest = _manifest(tmp_path, [("voice", "good.mp4"), ("music", "track.mp4")])
    seen: list[str] = []

    def recording_renderer(request: RenderRequest) -> int:
        seen.append(request.input.name)
        return _good_renderer(request)

    report = _run(
        tmp_path,
        manifest,
        [_case()],
        category="voice",
        renderer=recording_renderer,
    )

    assert seen == ["good.mp4"]
    assert report["filters"] == {"category": "voice", "split": None}
    assert report["corpus"]["selected_entries"] == 1
    assert [item["video_id"] for item in report["items"]] == ["voice/good"]
    assert report["aggregates"]["music"]["runs"] == 0
    assert report["aggregates"]["music"]["metrics"] == {}
    assert report["aggregates"]["voice"]["metrics"]["ssim"]["count"] == 1


def test_sweep_filters_split_and_intersects_category(tmp_path: Path) -> None:
    """The split filter selects matching entries and intersects with category."""
    manifest = _manifest(
        tmp_path,
        [("voice", "tune.mp4"), ("voice", "held.mp4"), ("music", "held-track.mp4")],
    )
    data = manifest.model_dump(mode="json")
    data["entries"][1]["split"] = "heldout"
    data["entries"][2]["split"] = "heldout"
    manifest = CorpusManifest.model_validate(data)
    seen: list[str] = []

    def recording_renderer(request: RenderRequest) -> int:
        seen.append(request.input.name)
        return _good_renderer(request)

    report = _run(
        tmp_path,
        manifest,
        [_case()],
        category="voice",
        split="heldout",
        renderer=recording_renderer,
    )

    assert seen == ["held.mp4"]
    assert report["filters"] == {"category": "voice", "split": "heldout"}
    assert report["corpus"]["selected_entries"] == 1
    assert [item["video_id"] for item in report["items"]] == ["voice/held"]


def test_sweep_cli_passes_split_filter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The CLI forwards --split to run_sweep."""
    manifest = _manifest(tmp_path, [("voice", "video.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
    cases_path = tmp_path / "cases.json"
    cases_path.write_text(
        json.dumps({"cases": [_case().model_dump(mode="json")]}),
        encoding="utf-8",
    )
    captured: dict[str, Any] = {}

    def fake_run(*args: Any, **kwargs: Any) -> dict[str, Any]:
        captured.update(kwargs)
        raise EngineError("stop", "stop")

    monkeypatch.setattr("video_uniq_engine.calibration.cli.run_sweep", fake_run)
    code = calibration_main(
        [
            "sweep",
            "--manifest",
            str(manifest_path),
            "--corpus-dir",
            str(tmp_path / "corpus"),
            "--cases",
            str(cases_path),
            "--output-dir",
            str(tmp_path / "cli-out"),
            "--split",
            "heldout",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["error"]["code"] == "stop"
    assert captured["split"] == "heldout"


def test_sweep_passes_absolute_overlay_manifest_to_render_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The sweep resolves the overlay manifest and puts it on every RenderRequest."""
    monkeypatch.chdir(tmp_path)
    manifest = _manifest(tmp_path, [("voice", "video.mp4")])
    (tmp_path / "overlay.json").write_text(
        '{"schema_version": 1, "overlays": []}',
        encoding="utf-8",
    )
    seen: list[Path | None] = []

    def recording_renderer(request: RenderRequest) -> int:
        seen.append(request.overlay_manifest)
        return _good_renderer(request)

    report = _run(
        tmp_path,
        manifest,
        [_case()],
        overlay_manifest=Path("overlay.json"),
        renderer=recording_renderer,
    )
    assert report["ok"] is True
    assert seen == [(tmp_path / "overlay.json").resolve()]


def test_sweep_cli_passes_overlay_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The CLI forwards --overlay-manifest to run_sweep."""
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        _manifest(tmp_path, [("voice", "video.mp4")]).model_dump_json(),
        encoding="utf-8",
    )
    cases_path = tmp_path / "cases.json"
    cases_path.write_text(
        json.dumps({"cases": [_case().model_dump(mode="json")]}),
        encoding="utf-8",
    )
    overlay_path = tmp_path / "overlay.json"
    captured: dict[str, Any] = {}

    def fake_run(*args: Any, **kwargs: Any) -> dict[str, Any]:
        captured.update(kwargs)
        raise EngineError("stop", "stop")

    monkeypatch.setattr("video_uniq_engine.calibration.cli.run_sweep", fake_run)
    code = calibration_main(
        [
            "sweep",
            "--manifest",
            str(manifest_path),
            "--corpus-dir",
            str(tmp_path / "corpus"),
            "--cases",
            str(cases_path),
            "--output-dir",
            str(tmp_path / "cli-out"),
            "--overlay-manifest",
            str(overlay_path),
        ]
    )
    assert code == 1
    assert captured["overlay_manifest"] == overlay_path
    capsys.readouterr()


def test_sweep_records_failure_evidence_and_continues(tmp_path: Path) -> None:
    """One broken video saves a rerun spec, failure record and keeps sweeping."""
    manifest = _manifest(
        tmp_path,
        [("voice", "broken.mp4"), ("voice", "good.mp4"), ("music", "track.mp4")],
    )

    def failing_renderer(request: RenderRequest) -> int:
        if request.input.name == "broken.mp4":
            request.result.write_text(
                json.dumps(
                    {
                        "status": "failed",
                        "error": {
                            "code": "ffmpeg_failed",
                            "message": "ffmpeg exited with 1: boom",
                        },
                    }
                ),
                encoding="utf-8",
            )
            return 1
        return _good_renderer(request)

    report = _run(tmp_path, manifest, [_case()], renderer=failing_renderer)
    output = tmp_path / "output"

    assert report["ok"] is False
    assert report["totals"] == {"runs": 3, "successes": 2, "failures": 1}
    assert report["aggregates"]["voice"]["failures"] == 1
    assert report["aggregates"]["voice"]["successes"] == 1
    assert report["aggregates"]["music"]["successes"] == 1
    assert len(report["contact_sheets"]) == 2
    failure = report["failures"][0]
    assert failure["case_id"] == "grain"
    assert failure["video_id"] == "voice/broken"
    assert failure["attempt"] == 0
    assert failure["error"] == {
        "code": "ffmpeg_failed",
        "step": "render",
        "message": "ffmpeg exited with 1: boom",
    }
    assert failure["ffmpeg_text"] == "ffmpeg exited with 1: boom"
    failure_path = output / failure["file"]
    rerun_path = output / failure["rerun_cases"]
    record = json.loads(failure_path.read_text(encoding="utf-8"))
    rerun = json.loads(rerun_path.read_text(encoding="utf-8"))
    assert record["render_result"]["status"] == "failed"
    assert record["output_path"] == failure["output_path"]
    assert record["input_path"].endswith("videos/voice/broken.mp4")
    assert record["result_path"].endswith(".json")
    assert not Path(record["output_path"]).exists()
    assert rerun["cases"][0]["id"] == "grain"
    assert rerun["cases"][0]["attempts"] == [0]
    assert [effect["name"] for effect in rerun["cases"][0]["effects"]] == ["noise_grain"]
    markdown = (output / "report.md").read_text(encoding="utf-8")
    assert "ffmpeg_failed" in markdown
    assert "voice/broken" in markdown


def test_sweep_records_renderer_and_measure_and_sheet_failures(tmp_path: Path) -> None:
    """Engine exceptions at each seam become failures with their step name."""

    def raising_renderer(request: RenderRequest) -> int:
        raise EngineError("asset_required", "overlay asset is required")

    report = _run(
        tmp_path,
        _manifest(tmp_path, [("voice", "video.mp4")]),
        [_case()],
        output=tmp_path / "out-a",
        renderer=raising_renderer,
    )
    assert report["failures"][0]["error"]["code"] == "asset_required"
    assert report["failures"][0]["ffmpeg_text"] is None

    def failing_measurer(source: Path, output: Path) -> dict[str, Any]:
        raise EngineError("qc_error", "measurement failed")

    report = _run(
        tmp_path,
        _manifest(tmp_path, [("voice", "video.mp4")]),
        [_case()],
        output=tmp_path / "out-b",
        measurer=failing_measurer,
    )
    assert report["failures"][0]["error"]["step"] == "measure"
    assert report["failures"][0]["error"]["message"] == "measurement failed"

    def failing_sheet(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("sheet exploded")

    report = _run(
        tmp_path,
        _manifest(tmp_path, [("voice", "video.mp4")]),
        [_case()],
        output=tmp_path / "out-c",
        sheet_builder=failing_sheet,
    )
    assert report["failures"][0]["error"]["code"] == "contact_sheet_failed"
    assert report["failures"][0]["error"]["step"] == "contact_sheet"


def test_sweep_records_non_json_result_and_missing_output(tmp_path: Path) -> None:
    """A renderer that exits non-zero without a result or omits output fails."""

    def silent_failure(request: RenderRequest) -> int:
        return 2

    report = _run(
        tmp_path,
        _manifest(tmp_path, [("voice", "video.mp4")]),
        [_case()],
        output=tmp_path / "out-a",
        renderer=silent_failure,
    )
    assert report["failures"][0]["error"]["code"] == "render_failed"
    assert "exited with 2" in report["failures"][0]["error"]["message"]

    def no_output(request: RenderRequest) -> int:
        request.result.write_text(
            json.dumps({"status": "completed", "seed": 7}),
            encoding="utf-8",
        )
        return 0

    report = _run(
        tmp_path,
        _manifest(tmp_path, [("voice", "video.mp4")]),
        [_case()],
        output=tmp_path / "out-b",
        renderer=no_output,
    )
    assert report["failures"][0]["error"]["code"] == "output_missing"
    assert report["failures"][0]["error"]["step"] == "validate"


def test_sweep_rejects_output_dir_policy_and_missing_ffmpeg(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-empty output is rejected; missing FFmpeg fails before any write."""
    corpus = tmp_path / "corpus"
    manifest = _manifest(tmp_path, [("voice", "video.mp4")])
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    keeper = occupied / "keep.txt"
    keeper.write_text("keep", encoding="utf-8")

    with pytest.raises(EngineError) as nonempty:
        _run(tmp_path, manifest, [_case()], output=occupied)
    assert nonempty.value.code == "output_dir_not_empty"
    assert keeper.read_text(encoding="utf-8") == "keep"
    assert not (occupied / "report.json").exists()

    file_target = tmp_path / "file-target"
    file_target.write_text("not a directory", encoding="utf-8")
    with pytest.raises(EngineError) as invalid:
        _run(tmp_path, manifest, [_case()], output=file_target)
    assert invalid.value.code == "output_dir_invalid"

    empty = tmp_path / "empty"
    empty.mkdir()
    report = _run(tmp_path, manifest, [_case()], output=empty)
    assert report["ok"] is True
    assert (empty / "report.json").is_file()

    missing = tmp_path / "ffmpeg-out"

    def no_ffmpeg() -> str:
        raise EngineError("ffmpeg_not_found", "ffmpeg was not found on PATH")

    monkeypatch.setattr(ffmpeg, "ffmpeg_binary", no_ffmpeg)
    with pytest.raises(EngineError) as missing_tools:
        run_sweep(
            manifest,
            corpus,
            [_case()],
            missing,
            renderer=_good_renderer,
            measurer=_good_measure,
            sheet_builder=_good_sheet,
        )
    assert missing_tools.value.code == "ffmpeg_not_found"
    assert not missing.exists()


def test_sweep_cli_reports_missing_ffmpeg_without_partial_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The CLI returns 1 with an engine error payload and no partial report."""
    corpus = tmp_path / "corpus"
    manifest = _manifest(tmp_path, [("voice", "video.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
    cases_path = tmp_path / "cases.json"
    cases_path.write_text(
        json.dumps({"cases": [_case().model_dump(mode="json")]}),
        encoding="utf-8",
    )
    output = tmp_path / "cli-out"

    def no_ffmpeg() -> str:
        raise EngineError("ffmpeg_not_found", "ffmpeg was not found on PATH")

    monkeypatch.setattr(ffmpeg, "ffmpeg_binary", no_ffmpeg)

    code = calibration_main(
        [
            "sweep",
            "--manifest",
            str(manifest_path),
            "--corpus-dir",
            str(corpus),
            "--cases",
            str(cases_path),
            "--output-dir",
            str(output),
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["error"]["code"] == "ffmpeg_not_found"
    assert not output.exists()


def test_safe_segment_is_deterministic_and_safe() -> None:
    """Unsafe identifiers get a stable hash suffix and bounded length."""
    first = safe_segment("voice/53_02")
    second = safe_segment("voice/53_02")
    assert first == second
    assert "/" not in first
    assert safe_segment("..").startswith("item-")
    assert safe_segment("..") != ".."
    assert len(safe_segment("a" * 200)) <= 80
