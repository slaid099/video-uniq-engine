"""Validation and report parsing helpers for existing render directories."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.baseline_common import (
    SWEEP_PROFILE_PREFIX,
    CopyArtifact,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.calibration.models import CorpusEntry

__all__ = [
    "RendersResult",
    "accept_profile",
    "collect_failures",
    "failure_entry",
    "is_sweep_report",
    "item_fields",
    "normalize_item",
    "read_report",
    "safe_relative_path",
]


@dataclass(frozen=True)
class RendersResult:
    """Artifacts, errors and effective profiles loaded from a render directory."""

    artifacts: list[CopyArtifact]
    errors: list[dict[str, Any]]
    effective_profiles: list[str]
    sweep_mode: bool


def read_report(renders_dir: Path) -> dict[str, Any]:
    """Read and validate ``report.json`` from a render directory."""
    report_path = renders_dir / "report.json"
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise EngineError("renders_invalid", f"report.json not found: {report_path}") from exc
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise EngineError("renders_invalid", f"cannot read {report_path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise EngineError("renders_invalid", "report.json must contain an object")
    if not isinstance(payload.get("items"), list):
        raise EngineError("renders_invalid", "report.json has no items list")
    return payload


def safe_relative_path(root: Path, raw: Any, field: str) -> Path:
    """Resolve a report path and enforce containment inside ``renders-dir``."""
    if not isinstance(raw, str) or not raw:
        raise EngineError("renders_invalid", f"render item requires a non-empty {field} path")
    relative = Path(raw)
    if relative.is_absolute() or ".." in relative.parts:
        raise EngineError("renders_invalid", f"render {field} path escapes renders-dir: {raw}")
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root):
        raise EngineError("renders_invalid", f"render {field} path escapes renders-dir: {raw}")
    return resolved


def is_sweep_report(report: dict[str, Any]) -> bool:
    """Detect the report layout produced by ``calibration sweep``."""
    for item in report["items"]:
        if isinstance(item, dict):
            profile = item.get("profile_id", item.get("profile"))
            if isinstance(profile, str) and profile.startswith(SWEEP_PROFILE_PREFIX):
                return True
    return isinstance(report.get("cases"), list) and "failures" in report


def accept_profile(
    profile: Any,
    *,
    selected: set[str],
    explicit_profiles: bool,
    sweep_mode: bool,
) -> str | None:
    """Return the accepted profile id or ``None`` when the item is filtered out."""
    if not isinstance(profile, str) or not profile:
        raise EngineError("renders_invalid", f"invalid profile in renders: {profile!r}")
    if profile in selected:
        return profile
    if sweep_mode and not explicit_profiles and profile.startswith(SWEEP_PROFILE_PREFIX):
        return profile
    if explicit_profiles:
        return None
    raise EngineError("renders_invalid", f"unknown profile_id in renders: {profile!r}")


def item_fields(item: dict[str, Any], known_videos: dict[str, CorpusEntry]) -> tuple[str, int, int]:
    """Validate and return video id, copy index candidate and attempt."""
    video_id = item.get("video_id")
    if video_id not in known_videos:
        raise EngineError("renders_invalid", f"unknown video_id in renders: {video_id!r}")
    attempt = item.get("attempt", 0)
    if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 0:
        raise EngineError("renders_invalid", "render item attempt must be a non-negative integer")
    explicit_copy = item.get("copy_index")
    if explicit_copy is not None and (
        not isinstance(explicit_copy, int) or isinstance(explicit_copy, bool) or explicit_copy < 0
    ):
        raise EngineError("renders_invalid", "render item copy_index must be an integer")
    copy_index = int(explicit_copy) if explicit_copy is not None else -1
    return str(video_id), copy_index, attempt


def _read_result(path: Path) -> Any:
    """Read a per-render result JSON document."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise EngineError("renders_invalid", f"cannot read {path}: {exc}") from exc


def normalize_item(
    raw: dict[str, Any],
    renders_root: Path,
    known_videos: dict[str, CorpusEntry],
    selected: set[str],
    explicit_profiles: bool,
    sweep_mode: bool,
) -> tuple[dict[str, Any], Any] | None:
    """Validate one report item and return normalized info plus its result record."""
    video_id, explicit_copy, attempt = item_fields(raw, known_videos)
    profile_id = accept_profile(
        raw.get("profile_id", raw.get("profile")),
        selected=selected,
        explicit_profiles=explicit_profiles,
        sweep_mode=sweep_mode,
    )
    if profile_id is None:
        return None
    output_path = safe_relative_path(renders_root, raw.get("output"), "output")
    result_path = safe_relative_path(renders_root, raw.get("result"), "result")
    if not output_path.is_file():
        raise EngineError("renders_invalid", f"render output missing: {output_path}")
    if not result_path.is_file():
        raise EngineError("renders_invalid", f"render result missing: {result_path}")
    record = _read_result(result_path)
    info = {
        "video_id": video_id,
        "profile_id": profile_id,
        "copy_index": explicit_copy,
        "attempt": attempt,
        "output": output_path,
        "result": result_path,
    }
    return info, record


def failure_entry(failure: Any, known_videos: dict[str, CorpusEntry]) -> dict[str, Any]:
    """Normalize one failure record from a sweep report."""
    if not isinstance(failure, dict):
        raise EngineError("renders_invalid", "sweep failure entries must be objects")
    video_id = failure.get("video_id")
    if video_id not in known_videos:
        raise EngineError("renders_invalid", f"unknown video_id in failures: {video_id!r}")
    raw_error = failure.get("error")
    error: dict[str, Any] = raw_error if isinstance(raw_error, dict) else {}
    profile = failure.get("profile_id", failure.get("profile"))
    attempt = failure.get("attempt", 0)
    if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 0:
        attempt = 0
    copy_index = failure.get("copy_index", attempt)
    if not isinstance(copy_index, int) or isinstance(copy_index, bool) or copy_index < 0:
        copy_index = attempt
    return {
        "stage": "sweep",
        "video_id": str(video_id),
        "profile_id": str(profile) if isinstance(profile, str) else "",
        "copy_index": copy_index,
        "attempt": attempt,
        "code": str(failure.get("code") or error.get("code") or "sweep_failure"),
        "message": str(
            failure.get("message")
            or error.get("message")
            or failure.get("step")
            or "sweep render failed"
        ),
    }


def _failure_selected(
    profile: str,
    selected: set[str],
    explicit_profiles: bool,
    sweep_mode: bool,
) -> bool:
    """Mirror item profile filtering for sweep failure records."""
    if explicit_profiles:
        return profile in selected
    if profile in selected:
        return True
    return sweep_mode and profile.startswith(SWEEP_PROFILE_PREFIX)


def collect_failures(
    report: dict[str, Any],
    known_videos: dict[str, CorpusEntry],
    selected_video_ids: set[str],
    selected_profiles: set[str],
    explicit_profiles: bool,
    sweep_mode: bool,
) -> tuple[list[dict[str, Any]], set[str]]:
    """Extract sweep failure records and their profile ids."""
    raw_failures = report.get("failures", [])
    if not isinstance(raw_failures, list):
        raise EngineError("renders_invalid", "report failures must be a list")
    errors: list[dict[str, Any]] = []
    profiles: set[str] = set()
    for failure in raw_failures:
        entry = failure_entry(failure, known_videos)
        if entry["video_id"] not in selected_video_ids:
            continue
        if not _failure_selected(
            entry["profile_id"],
            selected_profiles,
            explicit_profiles,
            sweep_mode,
        ):
            continue
        errors.append(entry)
        if entry["profile_id"].startswith(SWEEP_PROFILE_PREFIX):
            profiles.add(entry["profile_id"])
    if report.get("ok") is False and not raw_failures:
        errors.append(
            {
                "stage": "sweep",
                "video_id": None,
                "profile_id": None,
                "copy_index": None,
                "attempt": None,
                "code": "renders_report_not_ok",
                "message": "source sweep report is not ok",
            }
        )
    return errors, profiles
