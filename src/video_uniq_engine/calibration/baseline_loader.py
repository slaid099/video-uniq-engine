"""Read-only loader for existing sweep or baseline render directories."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.baseline_common import (
    guard_from_result,
    timings_from_result,
)
from video_uniq_engine.calibration.baseline_sweep_io import (
    collect_failures,
    is_sweep_report,
    normalize_item,
    read_report,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.calibration.models import (
    CopyArtifact,
    CorpusEntry,
    RendersResult,
)

__all__ = ["RendersResult", "load_renders"]


def _finalize_artifacts(parsed: list[tuple[dict[str, Any], Any]]) -> list[CopyArtifact]:
    """Sort parsed items and assign copy indexes when absent."""
    parsed.sort(
        key=lambda item: (
            item[0]["profile_id"],
            item[0]["video_id"],
            item[0]["attempt"],
            item[0]["copy_index"],
            str(item[0]["output"]),
        )
    )
    next_index: dict[tuple[str, str], int] = {}
    artifacts: list[CopyArtifact] = []
    for info, record in parsed:
        key = (info["profile_id"], info["video_id"])
        copy_index = info["copy_index"]
        if copy_index < 0:
            copy_index = next_index.get(key, 0)
        next_index[key] = max(next_index.get(key, 0), copy_index + 1)
        artifacts.append(
            CopyArtifact(
                video_id=info["video_id"],
                category=info["category"],
                profile_id=info["profile_id"],
                copy_index=copy_index,
                attempt=info["attempt"],
                output=str(info["output"]),
                result=str(info["result"]),
                guard=guard_from_result(record),
                render_timings_ms=timings_from_result(record),
            )
        )
    return artifacts


def _completeness_errors(
    artifacts: Sequence[CopyArtifact],
    entries: Sequence[CorpusEntry],
    profiles: Sequence[str],
    copies: int,
    *,
    sweep_default: bool,
) -> list[dict[str, Any]]:
    """Report missing renders for selected profile/video combinations."""
    counts: dict[tuple[str, str], int] = {}
    for artifact in artifacts:
        key = (artifact.profile_id, artifact.video_id)
        counts[key] = counts.get(key, 0) + 1
    errors: list[dict[str, Any]] = []
    required = 1 if sweep_default else copies
    for profile_id in profiles:
        for entry in entries:
            have = counts.get((profile_id, entry.id), 0)
            if have < required:
                errors.append(
                    {
                        "stage": "renders",
                        "video_id": entry.id,
                        "profile_id": profile_id,
                        "copy_index": None,
                        "attempt": None,
                        "code": "missing_renders",
                        "message": f"expected {required} renders, found {have}",
                    }
                )
    return errors


def _parse_items(
    report: dict[str, Any],
    renders_root: Path,
    known_videos: dict[str, CorpusEntry],
    selected_video_ids: set[str],
    selected_profiles: set[str],
    explicit_profiles: bool,
    sweep_mode: bool,
) -> list[tuple[dict[str, Any], Any]]:
    """Validate and filter report items into normalized records."""
    parsed: list[tuple[dict[str, Any], Any]] = []
    for raw in report["items"]:
        if not isinstance(raw, dict):
            raise EngineError("renders_invalid", "report item must be an object")
        video_id = raw.get("video_id")
        if video_id not in known_videos:
            raise EngineError("renders_invalid", f"unknown video_id in renders: {video_id!r}")
        if video_id not in selected_video_ids:
            continue
        normalized = normalize_item(
            raw,
            renders_root,
            known_videos,
            selected_profiles,
            explicit_profiles,
            sweep_mode,
        )
        if normalized is None:
            continue
        info, record = normalized
        info["category"] = known_videos[info["video_id"]].category
        parsed.append((info, record))
    return parsed


def _build_result(
    artifacts: Sequence[CopyArtifact],
    errors: Sequence[dict[str, Any]],
    entries: Sequence[CorpusEntry],
    effective: Sequence[str],
    copies: int,
    *,
    sweep_default: bool,
) -> RendersResult:
    """Finalize completeness checks and assemble the loader result."""
    if not artifacts and not errors:
        raise EngineError("renders_invalid", "renders-dir has no render items for the selection")
    all_errors = list(errors) + _completeness_errors(
        artifacts,
        entries,
        effective,
        copies,
        sweep_default=sweep_default,
    )
    return RendersResult(
        artifacts=list(artifacts),
        errors=all_errors,
        effective_profiles=list(effective),
        sweep_mode=sweep_default,
    )


def load_renders(
    renders_dir: Path,
    manifest_entries: Sequence[CorpusEntry],
    entries: Sequence[CorpusEntry],
    profiles: Sequence[str],
    copies: int,
    *,
    explicit_profiles: bool,
) -> RendersResult:
    """Load existing sweep outputs from ``--renders-dir`` without mutation."""
    renders_root = renders_dir.resolve()
    report = read_report(renders_root)
    known_videos = {entry.id: entry for entry in manifest_entries}
    selected_video_ids = {entry.id for entry in entries}
    sweep_mode = is_sweep_report(report)
    selected_profiles = set(profiles)
    parsed = _parse_items(
        report,
        renders_root,
        known_videos,
        selected_video_ids,
        selected_profiles,
        explicit_profiles,
        sweep_mode,
    )
    errors, failure_profiles = collect_failures(
        report,
        known_videos,
        selected_video_ids,
        selected_profiles,
        explicit_profiles,
        sweep_mode,
    )
    artifacts = _finalize_artifacts(parsed)
    sweep_default = sweep_mode and not explicit_profiles
    if sweep_default:
        effective = sorted({artifact.profile_id for artifact in artifacts} | failure_profiles)
    else:
        effective = list(profiles)
    return _build_result(
        artifacts,
        errors,
        entries,
        effective,
        copies,
        sweep_default=sweep_default,
    )
