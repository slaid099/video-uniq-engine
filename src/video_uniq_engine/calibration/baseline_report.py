"""Aggregation, Markdown rendering and deterministic output for the baseline."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

__all__ = [
    "aggregate",
    "baseline_markdown",
    "build_report",
    "judge_metadata",
    "totals",
    "unverified_entries",
    "write_baseline",
]

_STATUS_KEYS = {
    "passed": "passed",
    "failed": "failed",
    "unverified": "unverified",
    "judge_error": "judge_errors",
}


def _empty_bucket() -> dict[str, Any]:
    """Create one empty profile/category aggregate bucket."""
    return {
        "comparisons": 0,
        "passed": 0,
        "failed": 0,
        "unverified": 0,
        "judge_errors": 0,
        "failure_codes": {},
    }


def _add_failures(
    item: Mapping[str, Any],
    buckets: Sequence[dict[str, Any]],
    failure_codes: dict[str, int],
) -> None:
    """Accumulate failure codes into global and per-key counters."""
    for failure in item["verdict"]["failures"]:
        code = str(failure["code"])
        failure_codes[code] = failure_codes.get(code, 0) + 1
        for bucket in buckets:
            codes = bucket["failure_codes"]
            codes[code] = codes.get(code, 0) + 1


def aggregate(items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate verdict statuses and failure codes by profile/category."""
    by_profile: dict[str, dict[str, Any]] = {}
    by_category: dict[str, dict[str, Any]] = {}
    failure_codes: dict[str, int] = {}
    for item in items:
        profile_bucket = by_profile.setdefault(str(item["profile_id"]), _empty_bucket())
        category_bucket = by_category.setdefault(str(item["category"]), _empty_bucket())
        buckets = (profile_bucket, category_bucket)
        status_key = _STATUS_KEYS.get(str(item["verdict"]["status"]), "judge_errors")
        for bucket in buckets:
            bucket["comparisons"] += 1
            bucket[status_key] += 1
        if status_key == "failed":
            _add_failures(item, buckets, failure_codes)
    return {
        "by_profile": {key: by_profile[key] for key in sorted(by_profile)},
        "by_category": {key: by_category[key] for key in sorted(by_category)},
        "failure_codes": {key: failure_codes[key] for key in sorted(failure_codes)},
    }


def totals(
    items: Sequence[Mapping[str, Any]],
    errors: Sequence[Mapping[str, Any]],
) -> dict[str, int]:
    """Compute top-level comparison and guard counters."""
    statuses = [str(item["verdict"]["status"]) for item in items]
    qc_values = [item["guard"].get("qc_passed") for item in items]
    return {
        "comparisons": len(items),
        "passed": statuses.count("passed"),
        "failed": statuses.count("failed"),
        "unverified": statuses.count("unverified"),
        "judge_errors": statuses.count("judge_error"),
        "render_errors": len(errors),
        "qc_passed": sum(1 for value in qc_values if value is True),
        "qc_failed": sum(1 for value in qc_values if value is False),
    }


def judge_metadata(items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Collect observed judge versions and schema versions."""
    judge_versions: set[str] = set()
    schema_versions: set[int] = set()
    for item in items:
        verdict = item["verdict"]
        version = verdict.get("judge_version")
        if isinstance(version, str) and version:
            judge_versions.add(version)
        schema = verdict.get("schema_version")
        if isinstance(schema, int) and not isinstance(schema, bool):
            schema_versions.add(schema)
    return {
        "judge_versions": sorted(judge_versions),
        "schema_versions": sorted(schema_versions),
        "mixed_judge_versions": len(judge_versions) > 1,
    }


def unverified_entries(items: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Collect concise diagnostics for unverified and judge-error comparisons."""
    return [
        {
            "profile_id": item["profile_id"],
            "video_id": item["video_id"],
            "kind": item["kind"],
            "copy_index": item["copy_index"],
            "candidate_copy_index": item.get("candidate_copy_index"),
            "status": item["verdict"]["status"],
            "reason": item["verdict"]["reason"],
            "error": item["verdict"]["error"],
        }
        for item in items
        if item["verdict"]["status"] in {"unverified", "judge_error"}
    ]


def build_report(
    *,
    ok: bool,
    judge_cmd: str,
    judge_argv: Sequence[str],
    timeout_s: float,
    filters: Mapping[str, Any],
    entries: Sequence[Any],
    totals_block: Mapping[str, int],
    items: Sequence[Mapping[str, Any]],
    errors: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Assemble the versioned baseline report document."""
    metadata = judge_metadata(items)
    versions = metadata["judge_versions"]
    return {
        "schema_version": 1,
        "ok": ok,
        "judge_version": versions[0] if len(versions) == 1 else None,
        "judge": {
            "command": judge_cmd,
            "arguments": list(judge_argv),
            "timeout_s": timeout_s,
            **metadata,
        },
        "filters": dict(filters),
        "corpus": {
            "entries": [entry.id for entry in entries],
            "selected_entries": len(entries),
        },
        "totals": dict(totals_block),
        "aggregates": aggregate(items),
        "items": list(items),
        "errors": list(errors),
        "unverified": unverified_entries(items),
    }


def _cell(value: str) -> str:
    """Escape one Markdown table cell."""
    return " ".join(value.replace("|", "\\|").splitlines())


def _summary_lines(report: Mapping[str, Any]) -> list[str]:
    """Build the Markdown header and totals lines."""
    totals_block = report["totals"]
    judge = report["judge"]
    return [
        "# Content ID baseline",
        "",
        f"- OK: {str(report['ok']).lower()}",
        f"- Judge versions: {', '.join(judge['judge_versions']) or 'none'}",
        f"- Category filter: {report['filters']['category'] or 'all'}",
        f"- Split: {report['filters'].get('split') or 'all'}",
        f"- Copies: {report['filters']['copies']}",
        f"- Profiles: {', '.join(report['filters']['profiles'])}",
        f"- Comparisons: {totals_block['comparisons']}",
        f"- Passed: {totals_block['passed']}",
        f"- Failed: {totals_block['failed']}",
        f"- Unverified: {totals_block['unverified']}",
        f"- Judge errors: {totals_block['judge_errors']}",
        f"- Render errors: {totals_block['render_errors']}",
        f"- QC passed: {totals_block['qc_passed']}",
        f"- QC failed: {totals_block['qc_failed']}",
        "",
        "## Failure codes",
        "",
    ]


def _failure_lines(report: Mapping[str, Any]) -> list[str]:
    """Build the Markdown failure-code table."""
    failure_codes = report["aggregates"]["failure_codes"]
    if not failure_codes:
        return ["No failure codes were observed."]
    lines = ["| code | count |", "| --- | ---: |"]
    for code, count in failure_codes.items():
        lines.append(f"| {_cell(str(code))} | {count} |")
    return lines


def _profile_lines(report: Mapping[str, Any]) -> list[str]:
    """Build the Markdown per-profile table."""
    lines = [
        "",
        "## Profiles",
        "",
        "| profile | comparisons | passed | failed | unverified | judge_errors |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for profile_id, stats in report["aggregates"]["by_profile"].items():
        lines.append(
            f"| {_cell(str(profile_id))} | {stats['comparisons']} | {stats['passed']} "
            f"| {stats['failed']} | {stats['unverified']} | {stats['judge_errors']} |"
        )
    return lines


def _issue_lines(report: Mapping[str, Any]) -> list[str]:
    """Build Markdown sections for unverified items and render errors."""
    lines: list[str] = []
    if report["unverified"]:
        lines.extend(["", "## Unverified and judge errors", ""])
        for entry in report["unverified"]:
            lines.append(
                f"- `{entry['profile_id']}` / `{entry['video_id']}` / {entry['kind']} "
                f"copy {entry['copy_index']}: {entry['status']} "
                f"({entry['error'] or entry['reason'] or 'no reason'})"
            )
    if report["errors"]:
        lines.extend(["", "## Render errors", ""])
        for error in report["errors"]:
            lines.append(
                f"- `{error['video_id']}` / `{error['profile_id']}` copy {error['copy_index']}: "
                f"{error['code']} — {_cell(str(error['message']))}"
            )
    return lines


def baseline_markdown(report: Mapping[str, Any]) -> str:
    """Render a deterministic concise Markdown baseline summary."""
    lines = _summary_lines(report)
    lines.extend(_failure_lines(report))
    lines.extend(_profile_lines(report))
    lines.extend(_issue_lines(report))
    return "\n".join(lines).rstrip() + "\n"


def write_baseline(output_dir: Path, report: Mapping[str, Any]) -> None:
    """Write deterministic ``baseline.json`` and ``baseline.md`` files."""
    json_text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    (output_dir / "baseline.json").write_text(json_text, encoding="utf-8")
    (output_dir / "baseline.md").write_text(baseline_markdown(report), encoding="utf-8")
