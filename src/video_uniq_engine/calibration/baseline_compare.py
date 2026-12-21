"""Comparison pairing and per-pair judge records for the baseline report."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.baseline_common import ComparisonTarget, CopyArtifact
from video_uniq_engine.calibration.baseline_judge import JudgeOutcome

__all__ = ["build_comparisons", "compare_pair"]


def build_comparisons(artifacts: Sequence[CopyArtifact]) -> list[ComparisonTarget]:
    """Group copies by ``(profile_id, video_id)`` and build ordered pairs."""
    grouped: dict[tuple[str, str], list[CopyArtifact]] = {}
    for artifact in artifacts:
        grouped.setdefault((artifact.profile_id, artifact.video_id), []).append(artifact)
    targets: list[ComparisonTarget] = []
    for key in sorted(grouped):
        group = sorted(grouped[key], key=lambda item: (item.copy_index, item.attempt))
        for artifact in group:
            targets.append(ComparisonTarget("original_vs_copy", artifact, artifact))
        for left_index in range(len(group)):
            for right_index in range(left_index + 1, len(group)):
                left = group[left_index]
                right = group[right_index]
                if left.copy_index == right.copy_index:
                    continue
                targets.append(ComparisonTarget("copy_vs_copy", left, right))
    return targets


def _pair_paths(
    target: ComparisonTarget,
    original_path: Path,
) -> tuple[Path, Path, CopyArtifact]:
    """Return original/candidate paths and the candidate artifact for a pair."""
    left = target.left
    if target.kind == "original_vs_copy":
        return original_path, Path(left.output), left
    return Path(left.output), Path(target.right.output), target.right


def _verdict_record(fields: dict[str, Any]) -> dict[str, Any]:
    """Build the report's verdict block from judge outcome fields."""
    return {
        "status": fields["status"],
        "schema_version": fields["schema_version"],
        "judge_version": fields["judge_version"],
        "available": fields["available"],
        "checked": fields["checked"],
        "passed": fields["passed"],
        "failures": fields["failures"],
        "reason": fields["reason"],
        "exit_code": fields["exit_code"],
        "error": fields["error"],
    }


def compare_pair(
    target: ComparisonTarget,
    original_path: Path,
    judge_cmd: Sequence[str],
    timeout_s: float,
    judge: Callable[..., JudgeOutcome],
) -> dict[str, Any]:
    """Judge one comparison and assemble its report item."""
    left = target.left
    left_path, right_path, candidate = _pair_paths(target, original_path)
    outcome = judge(judge_cmd, left_path, right_path, timeout_s=timeout_s)
    fields = outcome.to_item_fields()
    return {
        "kind": target.kind,
        "video_id": left.video_id,
        "category": left.category,
        "profile_id": left.profile_id,
        "copy_index": left.copy_index,
        "attempt": left.attempt,
        "candidate_copy_index": candidate.copy_index,
        "candidate_attempt": candidate.attempt,
        "original_path": str(left_path),
        "candidate_path": str(right_path),
        "verdict": _verdict_record(fields),
        "judge": {
            "stdout": fields["stdout"],
            "stderr": fields["stderr"],
            "timings_ms": outcome.timings_ms,
        },
        "status": fields["status"],
        "qc_passed": left.guard.get("qc_passed"),
        "guard": left.guard,
        "timings_ms": {
            "render": left.render_timings_ms,
            "judge": outcome.timings_ms,
        },
    }
