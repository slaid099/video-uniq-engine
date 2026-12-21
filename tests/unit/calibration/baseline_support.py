"""Shared builders for the Content ID baseline unit tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.baseline_judge import JudgeOutcome
from video_uniq_engine.schemas.calibration.models import CorpusEntry, CorpusManifest
from video_uniq_engine.schemas.job.models import RenderRequest

SHA = "0" * 64
JUDGE_VERSION = "2026-12-21.1"


def manifest(tmp_path: Path, names: list[tuple[str, str]]) -> CorpusManifest:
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
                sha256=SHA,
            )
        )
    return CorpusManifest(schema_version=1, entries=tuple(entries))


def approvals(tmp_path: Path, ids: list[str], name: str = "approvals.json") -> Path:
    """Write an approvals document and return its path."""
    path = tmp_path / name
    path.write_text(json.dumps({"approved_profile_ids": ids}), encoding="utf-8")
    return path


def renderer(request: RenderRequest) -> int:
    """Fake renderer writing a completed result with QC and timings."""
    request.output.write_bytes(f"rendered:{request.output.name}".encode())
    request.result.write_text(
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
                "timings_ms": {"probe": 1, "render": 10, "qc": 2, "total": 13},
            }
        ),
        encoding="utf-8",
    )
    return 0


def verdict(
    *,
    passed: bool | None,
    failures: list[dict[str, str]] | None = None,
    available: bool = True,
    checked: bool = True,
    judge_version: str = JUDGE_VERSION,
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


def outcome(verdict_payload: dict[str, Any] | None, *, status: str | None = None) -> JudgeOutcome:
    """Wrap a verdict payload into a JudgeOutcome."""
    if status is None:
        if verdict_payload is None:
            status = "judge_error"
        elif (
            not verdict_payload["available"]
            or not verdict_payload["checked"]
            or verdict_payload["passed"] is None
        ):
            status = "unverified"
        else:
            status = "passed" if verdict_payload["passed"] else "failed"
    return JudgeOutcome(
        status=status,
        exit_code=0 if verdict_payload is not None else 2,
        verdict=verdict_payload,
        error=None if verdict_payload is not None else "judge error",
        stdout=json.dumps(verdict_payload) if verdict_payload is not None else "",
        stderr="",
        timings_ms=1.5,
    )


def render_item(
    renders: Path,
    video_id: str,
    profile_id: str,
    copy_index: int,
    *,
    profile_key: str = "profile_id",
    qc_passed: bool = True,
) -> dict[str, Any]:
    """Create one render item with its output and result files."""
    stem = f"{video_id.replace('/', '-')}-copy{copy_index}"
    output_rel = f"outputs/{stem}.mp4"
    result_rel = f"results/{stem}.json"
    (renders / output_rel).parent.mkdir(parents=True, exist_ok=True)
    (renders / result_rel).parent.mkdir(parents=True, exist_ok=True)
    (renders / output_rel).write_bytes(f"copy-{copy_index}".encode())
    (renders / result_rel).write_text(
        json.dumps(
            {
                "status": "completed",
                "qc": {"passed": qc_passed, "checks": []},
                "timings_ms": {"probe": 1, "render": 5, "qc": 1, "total": 7},
            }
        ),
        encoding="utf-8",
    )
    item: dict[str, Any] = {
        "video_id": video_id,
        "profile": profile_id,
        "copy_index": copy_index,
        "attempt": 0,
        "output": output_rel,
        "result": result_rel,
    }
    if profile_key == "profile_id":
        item["profile_id"] = profile_id
    return item
