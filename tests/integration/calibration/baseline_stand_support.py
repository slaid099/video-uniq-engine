"""Shared fixtures for baseline CLI integration tests."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from typing import Any

from video_uniq_engine.schemas.calibration.models import CorpusEntry, CorpusManifest

JUDGE_VERSION = "2026-12-21.1"

_JUDGE_SCRIPT = """# fake content-id
import json, os, sys
payload = {
    'schema_version': 1,
    'judge_version': os.environ.get('JUDGE_VERSION', '2026-12-21.1'),
    'available': True,
    'checked': True,
    'passed': True,
    'failures': [],
    'reason': None,
}
mode = os.environ.get('JUDGE_MODE', 'pass')
candidate = sys.argv[sys.argv.index('--candidate') + 1]
if mode == 'fail_copy1' and 'copy1' in candidate:
    payload['passed'] = False
    payload['failures'] = [
        {'code': 'video_fingerprint_match', 'message': 'video match'},
        {'code': 'audio_fingerprint_match', 'message': 'audio match'},
    ]
elif mode == 'unavailable':
    payload.update({
        'available': False,
        'checked': False,
        'passed': None,
        'failures': [],
        'reason': 'ffmpeg_not_available',
    })
elif mode == 'exit2':
    sys.exit(2)
elif mode == 'mixed':
    payload['judge_version'] = (
        '2026-12-21.2' if 'copy1' in candidate else '2026-12-21.1'
    )
print(json.dumps(payload))
"""


def manifest(tmp_path: Path, names: list[tuple[str, str]]) -> tuple[CorpusManifest, Path]:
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


def approvals(tmp_path: Path) -> Path:
    """Write an approvals file for a synthetic calibration profile."""
    path = tmp_path / "approvals.json"
    path.write_text(json.dumps({"approved_profile_ids": ["calib/audio-1"]}), encoding="utf-8")
    return path


def fake_judge(tmp_path: Path) -> str:
    """Write an executable fake judge honoring ``JUDGE_MODE`` and return its command."""
    script = tmp_path / "fake_content_id.py"
    script.write_text(f"#!{sys.executable}\n" + _JUDGE_SCRIPT, encoding="utf-8")
    script.chmod(0o755)
    return shlex.join([sys.executable, str(script)])


def render_item(
    renders: Path,
    video_id: str,
    copy_index: int,
    profile_id: str = "calib/audio-1",
) -> dict[str, Any]:
    """Create one render item with output, result, QC and timings files."""
    stem = f"{video_id.replace('/', '-')}-copy{copy_index}"
    output_rel = f"outputs/{stem}.mp4"
    result_rel = f"results/{stem}.json"
    for relative in (output_rel, result_rel):
        (renders / relative).parent.mkdir(parents=True, exist_ok=True)
    (renders / output_rel).write_bytes(f"copy-{copy_index}".encode())
    (renders / result_rel).write_text(
        json.dumps(
            {
                "status": "completed",
                "qc": {
                    "passed": True,
                    "checks": [
                        {"name": "duration", "status": "pass", "details": "ok", "reason": None}
                    ],
                },
                "timings_ms": {"probe": 2, "render": 20, "qc": 3, "total": 25},
            }
        ),
        encoding="utf-8",
    )
    return {
        "video_id": video_id,
        "profile": profile_id,
        "copy_index": copy_index,
        "attempt": 0,
        "output": output_rel,
        "result": result_rel,
    }


def sweep_renders(
    tmp_path: Path,
    copies: int = 3,
    *,
    category: str = "voice",
    video_id: str = "voice/a",
    name: str | None = None,
) -> Path:
    """Create a sweep-like render directory with results, QC and timings."""
    renders = tmp_path / (name or f"sweep-{category}-{copies}")
    renders.mkdir(parents=True)
    items = [render_item(renders, video_id, index) for index in range(copies)]
    (renders / "report.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    return renders


def combined_renders(tmp_path: Path) -> Path:
    """Build one renders-dir containing three voice copies and one music copy."""
    renders = sweep_renders(tmp_path, copies=3, category="voice")
    music = sweep_renders(
        tmp_path,
        copies=1,
        category="music",
        video_id="music/b",
        name="sweep-music",
    )
    items = json.loads((renders / "report.json").read_text(encoding="utf-8"))["items"]
    music_items = json.loads((music / "report.json").read_text(encoding="utf-8"))["items"]
    for item in music_items:
        for key in ("output", "result"):
            target = renders / item[key]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((music / item[key]).read_bytes())
    items.extend(music_items)
    (renders / "report.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    return renders
