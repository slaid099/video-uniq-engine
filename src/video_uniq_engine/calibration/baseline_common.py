"""Shared data types and validation helpers for the Content ID baseline."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.calibration.models import CorpusEntry, CorpusManifest
from video_uniq_engine.schemas.result.models import RenderResult

__all__ = [
    "BASELINE_SCHEMA_VERSION",
    "DEFAULT_APPROVALS_PATH",
    "SWEEP_PROFILE_PREFIX",
    "ComparisonTarget",
    "CopyArtifact",
    "artifact_name",
    "guard_from_result",
    "load_approvals",
    "partial_verdict",
    "prepare_output_dir",
    "resolve_profiles",
    "select_entries",
    "timings_from_result",
]

BASELINE_SCHEMA_VERSION = 1
DEFAULT_APPROVALS_PATH = Path("calibration/approvals/v0.1.0.json")
SWEEP_PROFILE_PREFIX = "calibration/"


@dataclass(frozen=True)
class CopyArtifact:
    """One rendered copy of a corpus video under a profile."""

    video_id: str
    category: str
    profile_id: str
    copy_index: int
    attempt: int
    output: str
    result: str | None
    guard: dict[str, Any]
    render_timings_ms: dict[str, Any]


@dataclass(frozen=True)
class ComparisonTarget:
    """Pair of copy artifacts to judge."""

    kind: str
    left: CopyArtifact
    right: CopyArtifact


def _partial_failures(raw: Any) -> list[dict[str, str]]:
    """Salvage failure entries that still have string code and message."""
    failures: list[dict[str, str]] = []
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, dict):
                code = entry.get("code")
                message = entry.get("message")
                if isinstance(code, str) and isinstance(message, str):
                    failures.append({"code": code, "message": message})
    return failures


def partial_verdict(stdout: str) -> dict[str, Any] | None:
    """Salvage observed version metadata from an otherwise invalid verdict."""
    try:
        raw = json.loads(stdout.strip())
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    schema = raw.get("schema_version")
    if type(schema) is not int:
        schema = None
    judge_version = raw.get("judge_version")
    if not isinstance(judge_version, str):
        judge_version = None
    available = raw.get("available")
    if not isinstance(available, bool):
        available = None
    checked = raw.get("checked")
    if not isinstance(checked, bool):
        checked = None
    passed = raw.get("passed")
    if passed is not None and not isinstance(passed, bool):
        passed = None
    reason = raw.get("reason")
    if reason is not None and not isinstance(reason, str):
        reason = None
    return {
        "schema_version": schema,
        "judge_version": judge_version,
        "available": available,
        "checked": checked,
        "passed": passed,
        "failures": _partial_failures(raw.get("failures")),
        "reason": reason,
    }


def load_approvals(path: Path) -> list[str]:
    """Load and validate the approved profile list from an approvals JSON file."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise EngineError("approvals_not_found", f"approvals file not found: {path}") from exc
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise EngineError("approvals_invalid", f"cannot read approvals file {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise EngineError("approvals_invalid", "approvals JSON must be an object")
    raw_profiles = payload.get("approved_profile_ids")
    if not isinstance(raw_profiles, list) or not raw_profiles:
        raise EngineError("approvals_invalid", "approved_profile_ids must be a non-empty list")
    profiles: list[str] = []
    for raw in raw_profiles:
        if not isinstance(raw, str) or not raw:
            raise EngineError("approvals_invalid", "approved_profile_ids must contain strings")
        profiles.append(raw)
    return profiles


def resolve_profiles(profiles: Sequence[str] | None, approvals_path: Path) -> list[str]:
    """Resolve and validate the profile selection for the baseline run."""
    approved = load_approvals(approvals_path)
    if profiles is None:
        return approved
    selected = [item.strip() for item in profiles]
    if not selected or any(not item for item in selected):
        raise EngineError("invalid_profiles", "--profiles must contain profile ids")
    if len(set(selected)) != len(selected):
        raise EngineError("invalid_profiles", "--profiles contains duplicate profile ids")
    unknown = [item for item in selected if item not in approved]
    if unknown:
        raise EngineError(
            "unknown_profile",
            f"profiles not in approvals: {', '.join(unknown)}",
        )
    return selected


def prepare_output_dir(output_dir: Path) -> Path:
    """Ensure the output directory is new or empty and return its resolved path."""
    resolved = output_dir.resolve()
    if resolved.exists():
        if not resolved.is_dir():
            raise EngineError("output_dir_invalid", f"output path is not a directory: {output_dir}")
        if any(resolved.iterdir()):
            raise EngineError(
                "output_dir_not_empty",
                f"output dir must be new or empty: {output_dir}",
            )
    else:
        try:
            resolved.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise EngineError(
                "output_dir_invalid",
                f"cannot create output dir {output_dir}: {exc}",
            ) from exc
    return resolved


def select_entries(
    manifest: CorpusManifest,
    corpus_dir: Path,
    category: str | None,
) -> list[CorpusEntry]:
    """Filter and order manifest entries by optional category."""
    entries = sorted(
        (entry for entry in manifest.entries if category is None or entry.category == category),
        key=lambda entry: (0 if entry.category == "voice" else 1, entry.path),
    )
    if not entries:
        raise EngineError("empty_corpus", "no corpus entries match the selection")
    for entry in entries:
        if not (corpus_dir / entry.path).is_file():
            raise EngineError(
                "missing_original",
                f"corpus file not found: {corpus_dir / entry.path}",
            )
    return entries


def _guard_checks(qc: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Normalize QC check records from a render result."""
    checks = qc.get("checks")
    normalized: list[dict[str, Any]] = []
    if isinstance(checks, list):
        for check in checks:
            if isinstance(check, dict):
                normalized.append(
                    {
                        "name": check.get("name"),
                        "status": check.get("status"),
                        "details": check.get("details"),
                        "reason": check.get("reason"),
                    }
                )
    return normalized


def guard_from_result(result: RenderResult | Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract guard fields from a render result without recomputing QC."""
    if result is None:
        return {"qc_passed": None, "checks": []}
    record = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(result)
    qc = record.get("qc")
    if not isinstance(qc, dict):
        return {"qc_passed": None, "checks": []}
    return {"qc_passed": qc.get("passed"), "checks": _guard_checks(qc)}


def timings_from_result(result: RenderResult | Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract render timings from a render result."""
    if result is None:
        return {}
    record = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(result)
    timings = record.get("timings_ms")
    if isinstance(timings, dict):
        return dict(timings)
    return {}


def artifact_name(video_id: str, profile_id: str, copy_index: int, attempt: int) -> str:
    """Build the deterministic filename stem for rendered copy artifacts."""
    from video_uniq_engine.calibration.evidence import safe_segment

    video = safe_segment(video_id)
    profile = safe_segment(profile_id)
    return f"{video}-{profile}-copy{copy_index}-attempt{attempt}"
