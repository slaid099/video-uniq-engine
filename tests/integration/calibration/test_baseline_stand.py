"""Integration tests: baseline CLI with a fake Content ID judge executable."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.baseline import run_baseline
from video_uniq_engine.calibration.cli import main
from video_uniq_engine.schemas.calibration.models import CorpusEntry, CorpusManifest
from video_uniq_engine.schemas.job.models import RenderRequest

pytestmark = pytest.mark.integration
_JUDGE_VERSION = "2026-12-21.1"


def _manifest(tmp_path: Path, names: list[tuple[str, str]]) -> tuple[CorpusManifest, Path]:
    """Create tiny corpus files and a manifest."""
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
                sha256="0" * 64,
            )
        )
    return CorpusManifest(schema_version=1, entries=tuple(entries)), corpus


def _approvals(tmp_path: Path) -> Path:
    """Write an approvals file for a synthetic calibration profile."""
    path = tmp_path / "approvals.json"
    path.write_text(
        json.dumps({"approved_profile_ids": ["calib/audio-1"]}),
        encoding="utf-8",
    )
    return path


def _fake_judge(tmp_path: Path) -> tuple[Path, str]:
    """Write an executable fake judge honoring ``JUDGE_MODE`` and return path/cmd."""
    script = tmp_path / "fake_content_id.py"
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "payload = {\n"
        "    'schema_version': 1,\n"
        "    'judge_version': os.environ.get('JUDGE_VERSION', '2026-12-21.1'),\n"
        "    'available': True,\n"
        "    'checked': True,\n"
        "    'passed': True,\n"
        "    'failures': [],\n"
        "    'reason': None,\n"
        "}\n"
        "mode = os.environ.get('JUDGE_MODE', 'pass')\n"
        "candidate = sys.argv[sys.argv.index('--candidate') + 1]\n"
        "if mode == 'fail_copy1' and 'copy1' in candidate:\n"
        "    payload['passed'] = False\n"
        "    payload['failures'] = [\n"
        "        {'code': 'video_fingerprint_match', 'message': 'video match'},\n"
        "        {'code': 'audio_fingerprint_match', 'message': 'audio match'},\n"
        "    ]\n"
        "elif mode == 'unavailable':\n"
        "    payload.update({\n"
        "        'available': False,\n"
        "        'checked': False,\n"
        "        'passed': None,\n"
        "        'failures': [],\n"
        "        'reason': 'ffmpeg_not_available',\n"
        "    })\n"
        "elif mode == 'exit2':\n"
        "    sys.exit(2)\n"
        "elif mode == 'mixed':\n"
        "    payload['judge_version'] = (\n"
        "        '2026-12-21.2' if 'copy1' in candidate else '2026-12-21.1'\n"
        "    )\n"
        "print(json.dumps(payload))\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return script, shlex.join([sys.executable, str(script)])


def _sweep_renders(
    tmp_path: Path,
    copies: int = 3,
    *,
    category: str = "voice",
    video_id: str = "voice/a",
) -> Path:
    """Create a sweep-like render directory with results, QC and timings."""
    renders = tmp_path / f"sweep-{category}-{copies}"
    (renders / "outputs").mkdir(parents=True)
    (renders / "results").mkdir()
    items: list[dict[str, Any]] = []
    for copy_index in range(copies):
        output_rel = f"outputs/{video_id.replace('/', '-')}-copy{copy_index}.mp4"
        result_rel = f"results/{video_id.replace('/', '-')}-copy{copy_index}.json"
        (renders / output_rel).write_bytes(f"copy-{copy_index}".encode())
        (renders / result_rel).write_text(
            json.dumps(
                {
                    "status": "completed",
                    "qc": {
                        "passed": True,
                        "checks": [
                            {
                                "name": "duration",
                                "status": "pass",
                                "details": "ok",
                                "reason": None,
                            }
                        ],
                    },
                    "timings_ms": {"probe": 2, "render": 20, "qc": 3, "total": 25},
                }
            ),
            encoding="utf-8",
        )
        items.append(
            {
                "video_id": video_id,
                "profile": "calib/audio-1",
                "copy_index": copy_index,
                "attempt": 0,
                "output": output_rel,
                "result": result_rel,
            }
        )
    (renders / "report.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    return renders


def test_baseline_cli_with_fake_judge_writes_report_and_keeps_renders_unchanged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI baseline judges existing renders with a fake executable and reports aggregates."""
    manifest, _corpus = _manifest(tmp_path, [("voice", "a.mp4"), ("music", "b.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
    renders = _sweep_renders(tmp_path, copies=3, category="voice")
    music_renders = _sweep_renders(tmp_path, copies=1, category="music", video_id="music/b")
    combined_items = json.loads((renders / "report.json").read_text(encoding="utf-8"))["items"]
    music_items = json.loads((music_renders / "report.json").read_text(encoding="utf-8"))["items"]
    for item in music_items:
        for key in ("output", "result"):
            source = music_renders / item[key]
            target = renders / item[key]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
    combined_items.extend(music_items)
    (renders / "report.json").write_text(json.dumps({"items": combined_items}), encoding="utf-8")
    before = sorted(str(path.relative_to(renders)) for path in renders.rglob("*"))

    _script, judge_cmd = _fake_judge(tmp_path)
    monkeypatch.setenv("JUDGE_MODE", "fail_copy1")
    monkeypatch.setenv("JUDGE_VERSION", _JUDGE_VERSION)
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
            str(_approvals(tmp_path)),
            "--copies",
            "3",
            "--renders-dir",
            str(renders),
            "--judge-cmd",
            judge_cmd,
            "--category",
            "voice",
            "--timeout",
            "10",
        ]
    )
    summary = json.loads(capsys.readouterr().out)
    assert code == 0
    assert summary["ok"] is True
    assert summary["baseline_json"] == str((output / "baseline.json").resolve())
    assert summary["baseline_md"] == str((output / "baseline.md").resolve())
    assert summary["totals"]["comparisons"] == 6
    assert sorted(str(path.relative_to(renders)) for path in renders.rglob("*")) == before

    report = json.loads((output / "baseline.json").read_text(encoding="utf-8"))
    assert report["schema_version"] == 1
    assert report["ok"] is True
    assert report["judge_version"] == _JUDGE_VERSION
    assert report["judge"]["judge_versions"] == [_JUDGE_VERSION]
    assert report["filters"]["category"] == "voice"
    assert report["filters"]["profiles"] == ["calib/audio-1"]
    assert report["totals"]["passed"] == 4
    assert report["totals"]["failed"] == 2
    assert report["totals"]["qc_passed"] == 6
    assert report["aggregates"]["failure_codes"] == {
        "audio_fingerprint_match": 2,
        "video_fingerprint_match": 2,
    }
    by_kind = [item["kind"] for item in report["items"]]
    assert by_kind.count("original_vs_copy") == 3
    assert by_kind.count("copy_vs_copy") == 3
    for item in report["items"]:
        assert item["video_id"] == "voice/a"
        assert item["category"] == "voice"
        assert item["verdict"]["judge_version"] == _JUDGE_VERSION
        assert item["verdict"]["exit_code"] == 0
        assert item["guard"]["qc_passed"] is True
        assert item["guard"]["checks"][0]["status"] == "pass"
        assert item["timings_ms"]["render"]["render"] == 20
        assert item["timings_ms"]["judge"] >= 0
    assert (output / "baseline.md").read_text(encoding="utf-8").startswith("# Content ID baseline")


def test_baseline_cli_unavailable_and_exit_errors_produce_ok_false(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Unavailable ffmpeg yields unverified items; exit 2 yields judge_error, both ok=false."""
    manifest, _corpus = _manifest(tmp_path, [("voice", "a.mp4")])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
    renders = _sweep_renders(tmp_path, copies=1)
    _script, judge_cmd = _fake_judge(tmp_path)

    for mode, expected_status in (("unavailable", "unverified"), ("exit2", "judge_error")):
        monkeypatch.setenv("JUDGE_MODE", mode)
        output = tmp_path / f"out-{mode}"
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
                str(_approvals(tmp_path)),
                "--copies",
                "1",
                "--renders-dir",
                str(renders),
                "--judge-cmd",
                judge_cmd,
            ]
        )
        summary = json.loads(capsys.readouterr().out)
        assert code == 0
        assert summary["ok"] is False
        report = json.loads((output / "baseline.json").read_text(encoding="utf-8"))
        assert report["ok"] is False
        assert report["items"][0]["verdict"]["status"] == expected_status
        assert report["unverified"][0]["status"] == expected_status
        if mode == "unavailable":
            assert report["totals"]["unverified"] == 1
            assert report["totals"]["judge_errors"] == 0
            assert report["items"][0]["verdict"]["reason"] == "ffmpeg_not_available"
            assert report["items"][0]["verdict"]["passed"] is None
        else:
            assert report["totals"]["judge_errors"] == 1
            assert report["items"][0]["verdict"]["exit_code"] == 2


def test_render_mode_with_fake_judge_executable_and_mixed_versions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Render mode runs the real subprocess seam and records mixed judge versions."""
    manifest, corpus = _manifest(tmp_path, [("voice", "a.mp4")])
    _script, judge_cmd = _fake_judge(tmp_path)
    monkeypatch.setenv("JUDGE_MODE", "mixed")

    def renderer(request: RenderRequest) -> int:
        request.output.write_bytes(b"rendered")
        request.result.write_text(
            json.dumps(
                {
                    "status": "completed",
                    "qc": {"passed": False, "checks": [{"name": "ssim", "status": "fail"}]},
                    "timings_ms": {"probe": 1, "render": 7, "qc": 2, "total": 10},
                }
            ),
            encoding="utf-8",
        )
        return 0

    report = run_baseline(
        manifest,
        corpus,
        tmp_path / "out",
        approvals_path=_approvals(tmp_path),
        copies=2,
        judge_cmd=judge_cmd,
        timeout_s=10.0,
        renderer=renderer,
    )
    assert len(report["items"]) == 3
    assert report["ok"] is True
    assert report["judge"]["mixed_judge_versions"] is True
    assert report["judge_version"] is None
    assert report["judge"]["judge_versions"] == ["2026-12-21.1", "2026-12-21.2"]
    assert report["totals"]["qc_passed"] == 0
    assert report["totals"]["qc_failed"] == 3
    assert all(item["verdict"]["passed"] is True for item in report["items"])
