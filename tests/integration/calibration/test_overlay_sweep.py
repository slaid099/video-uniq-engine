"""Integration tests: external overlay manifests through calibration sweep."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.cli import main

pytestmark = pytest.mark.integration

ASSET_ROOTS_ENV = "VIDEO_UNIQ_ENGINE_ASSET_ROOTS"


def _write_overlay_asset(root: Path, ffmpeg: str) -> Path:
    """Create a tiny red overlay video under the asset root."""
    asset = root / "overlays" / "badge.mp4"
    asset.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=64x64:r=30:d=3",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(asset),
        ],
        check=True,
        capture_output=True,
    )
    return asset


def _write_manifest(tmp_path: Path, asset: Path) -> tuple[Path, str]:
    """Write an external overlay manifest and return its path and asset sha256."""
    asset_sha = hashlib.sha256(asset.read_bytes()).hexdigest()
    manifest = {
        "schema_version": 1,
        "overlays": [
            {
                "id": "badge",
                "path": "overlays/badge.mp4",
                "sha256": asset_sha,
            }
        ],
    }
    path = tmp_path / "overlay-manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path, asset_sha


def _write_case_file(tmp_path: Path, *, name: str, with_overlay: bool) -> Path:
    """Write a one-case sweep cases file."""
    effects: list[dict[str, Any]] = []
    if with_overlay:
        effects.append(
            {
                "name": "overlay",
                "params": {
                    "overlay_dir": "overlays",
                    "overlay_probability_min": 1.0,
                    "overlay_probability_max": 1.0,
                    "overlay_require_asset": True,
                    "overlay_blend_mode_enabled": False,
                    "overlay_position": "full",
                    "overlay_speed_min": 1.0,
                    "overlay_speed_max": 1.0,
                    "overlay_reverse_enabled": False,
                    "overlay_opacity_min": 0.5,
                    "overlay_opacity_max": 0.5,
                },
            }
        )
    else:
        effects.append(
            {
                "name": "noise_grain",
                "params": {
                    "noise_grain_probability_min": 0.05,
                    "noise_grain_probability_max": 0.1,
                    "noise_grain_min": 1,
                    "noise_grain_max": 2,
                },
            }
        )
    path = tmp_path / name
    path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": name.replace(".json", ""),
                        "effects": effects,
                        "attempts": [0],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return path


def _write_corpus(
    tmp_path: Path,
    synthetic_source: Path,
) -> tuple[Path, Path]:
    """Create a one-video corpus and its manifest."""
    corpus = tmp_path / "corpus"
    video_dir = corpus / "videos" / "voice"
    video_dir.mkdir(parents=True)
    good = video_dir / "clip.mp4"
    shutil.copy2(synthetic_source, good)
    entry = {
        "id": "voice/clip",
        "path": "videos/voice/clip.mp4",
        "category": "voice",
        "has_text": True,
        "duration_s": 3.0,
        "width": 320,
        "height": 240,
        "fps": 30.0,
        "audio": True,
        "bytes": good.stat().st_size,
        "sha256": hashlib.sha256(good.read_bytes()).hexdigest(),
    }
    manifest_path = tmp_path / "corpus-manifest.json"
    manifest_path.write_text(
        json.dumps({"schema_version": 1, "entries": [entry]}),
        encoding="utf-8",
    )
    return corpus, manifest_path


def test_overlay_manifest_applies_in_sweep(
    synthetic_source: Path,
    tmp_path: Path,
    ffmpeg_path: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A sweep case with overlay applies the external asset and records evidence."""
    corpus, corpus_manifest = _write_corpus(tmp_path, synthetic_source)
    asset_root = tmp_path / "assets"
    asset = _write_overlay_asset(asset_root, ffmpeg_path)
    overlay_manifest, asset_sha = _write_manifest(tmp_path, asset)
    manifest_sha = hashlib.sha256(overlay_manifest.read_bytes()).hexdigest()
    cases = _write_case_file(tmp_path, name="overlay-apply.json", with_overlay=True)
    output = tmp_path / "output"
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(asset_root))

    code = main(
        [
            "sweep",
            "--manifest",
            str(corpus_manifest),
            "--corpus-dir",
            str(corpus),
            "--cases",
            str(cases),
            "--output-dir",
            str(output),
            "--overlay-manifest",
            str(overlay_manifest),
        ]
    )

    summary = json.loads(capsys.readouterr().out)
    assert code == 0
    assert summary["ok"] is True, summary
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["ok"] is True
    item = report["items"][0]
    assert item["status"] == "ok"
    result = json.loads((output / item["result"]).read_text(encoding="utf-8"))
    overlay = result["overlay"]
    assert overlay["decision"] == "apply"
    assert overlay["asset_id"] == "badge"
    assert overlay["asset_sha256"] == asset_sha
    assert overlay["manifest_sha256"] == manifest_sha
    assert overlay["reason"] is None


def test_overlay_manifest_without_overlay_effect_is_invalid_job(
    synthetic_source: Path,
    tmp_path: Path,
    ffmpeg_path: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Passing a manifest to a case without overlay fails with invalid_job."""
    corpus, corpus_manifest = _write_corpus(tmp_path, synthetic_source)
    asset_root = tmp_path / "assets"
    asset = _write_overlay_asset(asset_root, ffmpeg_path)
    overlay_manifest, _ = _write_manifest(tmp_path, asset)
    cases = _write_case_file(tmp_path, name="no-overlay.json", with_overlay=False)
    output = tmp_path / "output"
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(asset_root))

    code = main(
        [
            "sweep",
            "--manifest",
            str(corpus_manifest),
            "--corpus-dir",
            str(corpus),
            "--cases",
            str(cases),
            "--output-dir",
            str(output),
            "--overlay-manifest",
            str(overlay_manifest),
        ]
    )

    assert code == 0
    capsys.readouterr()
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert report["items"] == []
    failure = report["failures"][0]
    assert failure["error"]["code"] == "invalid_job"


def test_baseline_forwards_overlay_manifest_to_renderer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Baseline render mode forwards the resolved manifest to every copy."""
    from tests.unit.calibration.baseline_support import (
        approvals,
        manifest,
        outcome,
        renderer,
        verdict,
    )

    from video_uniq_engine.calibration.baseline import run_baseline

    seen: list[Path | None] = []
    results: list[Path] = []

    def _recording_renderer(request: Any) -> Any:
        seen.append(request.overlay_manifest)
        code = renderer(request)
        results.append(request.result)
        payload = json.loads(request.result.read_text(encoding="utf-8"))
        if request.overlay_manifest is not None:
            payload["overlay"] = {
                "manifest_sha256": hashlib.sha256(
                    request.overlay_manifest.read_bytes()
                ).hexdigest(),
                "decision": "apply",
                "reason": None,
                "asset_id": "badge",
                "asset_sha256": "0" * 64,
                "params": {},
            }
            request.result.write_text(json.dumps(payload), encoding="utf-8")
        return code

    manifest_path = (tmp_path / "overlay.json").resolve()
    manifest_path.write_text('{"schema_version": 1, "overlays": []}', encoding="utf-8")
    corpus_manifest = manifest(tmp_path, [("voice", "clip.mp4")])
    output = tmp_path / "out"
    report = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        output,
        approvals_path=approvals(tmp_path, ["calib/audio-1"]),
        copies=2,
        overlay_manifest=manifest_path,
        renderer=_recording_renderer,
        judge=lambda *args, **kwargs: outcome(verdict(passed=True)),
    )
    assert report["ok"] is True
    assert seen == [manifest_path, manifest_path]
    assert results
    for result_path in results:
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        assert payload["overlay"]["decision"] == "apply"
