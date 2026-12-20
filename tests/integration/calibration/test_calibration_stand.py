"""Integration test: real FFmpeg calibration sweep on synthetic and broken video."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.cli import main

pytestmark = pytest.mark.integration


def _entry(
    entry_id: str,
    path: Path,
    relative_path: str,
) -> dict[str, Any]:
    """Build a manifest entry with real byte size and digest."""
    payload = path.read_bytes()
    return {
        "id": entry_id,
        "path": relative_path,
        "category": "voice",
        "has_text": True,
        "duration_s": 3.0,
        "width": 320,
        "height": 240,
        "fps": 30.0,
        "audio": True,
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def _write_documents(
    tmp_path: Path,
    synthetic_source: Path,
) -> tuple[Path, Path, Path, Path]:
    """Create one good and one broken corpus video plus manifest and cases."""
    corpus = tmp_path / "corpus"
    good_dir = corpus / "videos" / "voice"
    good_dir.mkdir(parents=True)
    good = good_dir / "synthetic.mp4"
    broken = good_dir / "broken.mp4"
    shutil.copy2(synthetic_source, good)
    broken.write_bytes(b"this is not a media file")
    manifest = {
        "schema_version": 1,
        "entries": [
            _entry("voice/synthetic", good, "videos/voice/synthetic.mp4"),
            _entry("voice/broken", broken, "videos/voice/broken.mp4"),
        ],
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    cases_path = tmp_path / "cases.json"
    cases_path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": "smoke-noise-grain",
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
                        "attempts": [0],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return corpus, manifest_path, cases_path, tmp_path / "output"


def test_real_ffmpeg_sweep_writes_reports_sheets_and_failure_evidence(
    synthetic_source: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A real sweep renders, measures, sheets and survives one broken video."""
    corpus, manifest_path, cases_path, output = _write_documents(tmp_path, synthetic_source)

    code = main(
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

    summary = json.loads(capsys.readouterr().out)
    assert code == 0
    assert summary["output_dir"] == str(output.resolve())
    assert summary["totals"]["runs"] == 2
    assert summary["totals"]["successes"] == 1
    assert summary["totals"]["failures"] == 1
    assert (output / "report.json").is_file()
    assert (output / "report.md").is_file()

    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert report["totals"] == {"runs": 2, "successes": 1, "failures": 1}
    item = report["items"][0]
    assert item["video_id"] == "voice/synthetic"
    assert (output / item["output"]).is_file()
    assert (output / item["result"]).is_file()
    metrics = item["metrics"]
    assert metrics["output_video_bitrate_kbps"] is not None
    assert metrics["output_video_bitrate_kbps"] > 0
    assert metrics["output_audio_bitrate_kbps"] is not None
    assert metrics["output_audio_bitrate_kbps"] > 0
    assert metrics["output_size_bytes"] == (output / item["output"]).stat().st_size
    assert metrics["ssim"]["status"] == "ok"
    assert metrics["ssim"]["value"] is not None
    assert metrics["psnr"]["status"] == "ok"
    assert metrics["psnr"]["value"] is not None
    assert metrics["faces"]["status"] in {"ok", "skip"}
    assert metrics["audio"]["status"] == "ok"
    assert metrics["audio"]["integrated_lufs"] is not None
    assert metrics["vmaf"]["status"] in {"ok", "skip"}
    if metrics["vmaf"]["status"] == "skip":
        assert metrics["vmaf"]["reason"]
    else:
        assert isinstance(metrics["vmaf"]["value"], float)

    voice = report["aggregates"]["voice"]
    assert voice["runs"] == 2
    assert voice["successes"] == 1
    assert voice["failures"] == 1
    assert voice["metrics"]["ssim"]["count"] == 1
    assert voice["metrics"]["ssim"]["min"] == metrics["ssim"]["value"]
    assert voice["metrics"]["output_video_bitrate_kbps"]["count"] == 1
    assert voice["metrics"]["output_audio_bitrate_kbps"]["count"] == 1
    assert voice["metrics"]["output_size_bytes"]["min"] == metrics["output_size_bytes"]
    assert voice["metrics"]["audio_integrated_lufs"]["count"] == 1
    if metrics["faces"]["status"] == "skip":
        assert metrics["faces"]["reason"] == "no_faces"
        assert "face_crop_ssim_mean" not in voice["metrics"]
    else:
        assert voice["metrics"]["face_source_count"]["count"] == 1
        if metrics["faces"]["matched_regions"] > 0:
            assert metrics["faces"]["crop_ssim_mean"] is not None
            assert voice["metrics"]["face_crop_ssim_mean"]["count"] == 1

    assert len(report["contact_sheets"]) == 1
    sheet = report["contact_sheets"][0]
    png = output / sheet["png"]
    assert png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    cell_map = json.loads((output / sheet["map"]).read_text(encoding="utf-8"))
    assert cell_map["columns"] == len(cell_map["cells"])
    kinds = [cell["kind"] for cell in cell_map["cells"]]
    assert kinds == ["source", "result"] * (len(kinds) // 2)
    assert all(isinstance(cell["timestamp_s"], (int, float)) for cell in cell_map["cells"])
    index = json.loads((output / "contact_sheets" / "index.json").read_text(encoding="utf-8"))
    assert index["sheets"] == report["contact_sheets"]

    failure = report["failures"][0]
    assert failure["video_id"] == "voice/broken"
    assert failure["case_id"] == "smoke-noise-grain"
    assert failure["attempt"] == 0
    assert failure["error"]["code"]
    assert failure["error"]["step"] in {"validate", "render"}
    assert failure["error"]["message"]
    record = json.loads((output / failure["file"]).read_text(encoding="utf-8"))
    assert record["category"] == "voice"
    assert record["video_id"] == "voice/broken"
    assert record["case_id"] == "smoke-noise-grain"
    assert record["attempt"] == 0
    assert record["error"]["code"] == failure["error"]["code"]
    rerun = json.loads((output / failure["rerun_cases"]).read_text(encoding="utf-8"))
    assert rerun["cases"][0]["id"] == "smoke-noise-grain"
    assert rerun["cases"][0]["attempts"] == [0]
    assert record["rerun"]["cases"] == rerun
    assert Path(record["input_path"]).is_file()
    output_path = Path(record["output_path"])
    assert output_path.is_relative_to(output.resolve())
    assert output_path.name.startswith("voice_broken-")
    assert output_path.name.endswith("-attempt0.mp4")

    markdown = (output / "report.md").read_text(encoding="utf-8")
    assert "# Calibration sweep report" in markdown
    assert "### voice" in markdown
    assert "voice/broken" in markdown
