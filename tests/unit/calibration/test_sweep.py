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
    """Fake measurer returning every stand metric family."""
    return {
        "source_duration_s": 3.0,
        "output_duration_s": 3.0,
        "output_size_bytes": 12_345,
        "output_video_bitrate_kbps": 4000.0,
        "output_audio_bitrate_kbps": 128.0,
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
    video_id: str | None = None,
    contact_sheets: bool = True,
    overlay_manifest: Path | None = None,
    max_output_bytes: int | None = None,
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
        video_id=video_id,
        contact_sheets=contact_sheets,
        overlay_manifest=overlay_manifest,
        max_output_bytes=max_output_bytes,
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
    assert voice["metrics"]["output_video_bitrate_kbps"]["count"] == 4
    assert voice["metrics"]["output_video_bitrate_kbps"]["min"] == 4000.0
    assert voice["metrics"]["output_size_bytes"]["count"] == 4
    assert voice["metrics"]["audio_integrated_lufs"]["count"] == 4
    assert voice["metrics"]["audio_integrated_lufs"]["mean"] == pytest.approx(-18.0)
    assert set(voice["metrics"]) == {
        "audio_integrated_lufs",
        "audio_peak_dbfs",
        "audio_rms_dbfs",
        "output_audio_bitrate_kbps",
        "output_size_bytes",
        "output_video_bitrate_kbps",
    }
    assert set(voice["cases"]) == {"grain"}
    assert set(voice["videos"]) == {"voice/good", "voice/other"}
    assert report["aggregates"]["music"]["runs"] == 2
    assert json.loads((output / "report.json").read_text(encoding="utf-8")) == report
    markdown = (output / "report.md").read_text(encoding="utf-8")
    assert "# Calibration sweep report" in markdown
    assert "- Split: all" in markdown
    assert "### voice" in markdown
    assert "### music" in markdown
    assert "| output_video_bitrate_kbps |" in markdown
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
    assert report["aggregates"]["voice"]["metrics"]["audio_integrated_lufs"]["count"] == 1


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


def test_sweep_video_id_selects_one_clip_and_skips_contact_sheets(tmp_path: Path) -> None:
    """An exact video id narrows the sweep to one clip without contact sheets."""
    manifest = _manifest(tmp_path, [("voice", "good.mp4"), ("voice", "other.mp4")])
    seen: list[str] = []

    def recording_renderer(request: RenderRequest) -> int:
        seen.append(request.input.name)
        return _good_renderer(request)

    def unexpected_sheet(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise AssertionError("contact sheets must not be built")

    report = _run(
        tmp_path,
        manifest,
        [_case()],
        video_id="voice/good",
        contact_sheets=False,
        renderer=recording_renderer,
        sheet_builder=unexpected_sheet,
    )

    assert seen == ["good.mp4"]
    assert report["ok"] is True
    assert report["totals"] == {"runs": 1, "successes": 1, "failures": 0}
    assert report["filters"] == {"category": None, "split": None}
    assert report["corpus"]["selected_entries"] == 1
    assert report["contact_sheets"] == []
    assert [item["video_id"] for item in report["items"]] == ["voice/good"]
    assert report["items"][0]["contact_sheet"] is None
    assert not (tmp_path / "output" / "contact_sheets").exists()


def test_sweep_video_id_unknown_or_empty_selection_is_a_video_id_error(
    tmp_path: Path,
) -> None:
    """An unknown or filtered-out video id fails before any output is created."""
    manifest = _manifest(tmp_path, [("voice", "good.mp4")])

    with pytest.raises(EngineError) as unknown:
        _run(tmp_path, manifest, [_case()], video_id="voice/missing")
    assert unknown.value.code == "video_id_not_found"
    assert not (tmp_path / "output").exists()

    with pytest.raises(EngineError) as filtered:
        _run(tmp_path, manifest, [_case()], split="heldout", video_id="voice/good")
    assert filtered.value.code == "video_id_not_found"
    assert not (tmp_path / "output").exists()


def test_sweep_cli_video_id_errors_exit_two(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The CLI returns exit 2 for unknown and filtered-out video ids."""
    manifest = _manifest(tmp_path, [("voice", "video.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
    cases_path = tmp_path / "cases.json"
    cases_path.write_text(
        json.dumps({"cases": [_case().model_dump(mode="json")]}),
        encoding="utf-8",
    )
    output = tmp_path / "cli-video-out"

    def run_cli(*extra: str) -> tuple[int, dict[str, Any]]:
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
                str(output),
                *extra,
            ]
        )
        return code, json.loads(capsys.readouterr().out)

    code, payload = run_cli("--video-id", "voice/missing")
    assert code == 2
    assert payload["error"]["code"] == "video_id_not_found"
    assert not output.exists()

    code, payload = run_cli("--split", "heldout", "--video-id", "voice/video")
    assert code == 2
    assert payload["error"]["code"] == "video_id_not_found"
    assert not output.exists()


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
            "--video-id",
            "voice/video",
            "--no-contact-sheets",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["error"]["code"] == "stop"
    assert captured["split"] == "heldout"
    assert captured["video_id"] == "voice/video"
    assert captured["contact_sheets"] is False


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


@pytest.mark.parametrize("cap", [0, -1])
def test_sweep_rejects_invalid_max_output_bytes(cap: int, tmp_path: Path) -> None:
    """A non-positive cap fails before any output directory is created."""
    corpus_manifest = _manifest(tmp_path, [("voice", "good.mp4")])

    with pytest.raises(EngineError) as excinfo:
        _run(tmp_path, corpus_manifest, [_case()], max_output_bytes=cap)

    assert excinfo.value.code == "invalid_max_output_bytes"
    assert not (tmp_path / "output").exists()


def test_sweep_default_cap_is_not_passed_explicitly(tmp_path: Path) -> None:
    """Without an explicit cap the request keeps the engine default."""
    corpus_manifest = _manifest(tmp_path, [("voice", "good.mp4")])
    seen: list[RenderRequest] = []

    def recording(request: RenderRequest) -> int:
        seen.append(request)
        return _good_renderer(request)

    _run(tmp_path, corpus_manifest, [_case()], renderer=recording)

    assert seen
    assert all(request.max_output_bytes == 50_000_000 for request in seen)
    assert all(request.max_output_bytes_source == "default" for request in seen)
    assert all("max_output_bytes" not in request.model_fields_set for request in seen)


def test_sweep_passes_an_explicit_cap_to_every_request(tmp_path: Path) -> None:
    """An explicit cap is validated and reaches each render request."""
    corpus_manifest = _manifest(tmp_path, [("voice", "good.mp4"), ("music", "track.mp4")])
    seen: list[RenderRequest] = []

    def recording(request: RenderRequest) -> int:
        seen.append(request)
        return _good_renderer(request)

    _run(tmp_path, corpus_manifest, [_case()], renderer=recording, max_output_bytes=5000)

    assert len(seen) == 2
    assert all(request.max_output_bytes == 5000 for request in seen)
    assert all(request.max_output_bytes_source == "external" for request in seen)


def test_sweep_deletes_an_oversize_output_and_records_the_failure(
    tmp_path: Path,
) -> None:
    """A render above ``min(M, 2*S)`` is removed and reported as a failure."""
    corpus_manifest = _manifest(tmp_path, [("voice", "good.mp4")])

    def heavy_renderer(request: RenderRequest) -> int:
        request.output.write_bytes(b"x" * 100)
        request.result.write_text(
            json.dumps({"status": "completed", "seed": 42}),
            encoding="utf-8",
        )
        return 0

    report = _run(tmp_path, corpus_manifest, [_case()], renderer=heavy_renderer)
    output = tmp_path / "output"

    assert report["ok"] is False
    assert report["totals"] == {"runs": 1, "successes": 0, "failures": 1}
    failure = report["failures"][0]
    assert failure["error"]["code"] == "output_too_large"
    assert failure["error"]["step"] == "render"
    assert "limit" in failure["error"]["message"]
    assert list((output / "outputs").rglob("*.mp4")) == []
