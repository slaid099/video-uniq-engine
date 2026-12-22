"""Deterministic calibration report construction and rendering."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

__all__ = ["build_report", "render_markdown", "write_report"]

_CATEGORIES = ("voice", "music")
_METRIC_PATHS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("output_video_bitrate_kbps", ("output_video_bitrate_kbps",)),
    ("output_audio_bitrate_kbps", ("output_audio_bitrate_kbps",)),
    ("output_size_bytes", ("output_size_bytes",)),
    ("ssim", ("ssim", "value")),
    ("psnr", ("psnr", "value")),
    ("vmaf", ("vmaf", "value")),
    ("face_crop_ssim_mean", ("faces", "crop_ssim_mean")),
    ("face_crop_ssim_min", ("faces", "crop_ssim_min")),
    ("face_crop_psnr_mean", ("faces", "crop_psnr_mean")),
    ("face_crop_psnr_min", ("faces", "crop_psnr_min")),
    ("face_source_mean_confidence", ("faces", "source_mean_confidence")),
    ("face_output_mean_confidence", ("faces", "output_mean_confidence")),
    ("face_source_count", ("faces", "source_faces")),
    ("face_output_count", ("faces", "output_faces")),
    ("audio_integrated_lufs", ("audio", "integrated_lufs")),
    ("audio_peak_dbfs", ("audio", "peak_dbfs")),
    ("audio_rms_dbfs", ("audio", "rms_dbfs")),
)


def _record_order(record: Mapping[str, Any]) -> tuple[str, int, str, int]:
    """Return the deterministic case/category/video/attempt sort key."""
    return (
        str(record["case_id"]),
        _category_rank(str(record["category"])),
        str(record["video_id"]),
        int(record["attempt"]),
    )


def _ordered(records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return records sorted by the canonical sweep order."""
    return sorted(records, key=_record_order)


def build_report(
    *,
    manifest_entry_count: int,
    selected_entry_count: int,
    cases: Sequence[dict[str, Any]],
    items: Sequence[dict[str, Any]],
    failures: Sequence[dict[str, Any]],
    sheets: Sequence[dict[str, Any]],
    category: str | None,
    split: str | None = None,
) -> dict[str, Any]:
    """Assemble the sorted, JSON-serializable sweep report."""
    ordered_items = _ordered(items)
    ordered_failures = _ordered(failures)
    ordered_sheets = _ordered(sheets)
    aggregates = {
        category_name: _category_aggregate(
            ordered_items,
            ordered_failures,
            category_name,
        )
        for category_name in _CATEGORIES
    }
    return {
        "schema_version": 1,
        "ok": not ordered_failures,
        "filters": {"category": category, "split": split},
        "corpus": {
            "manifest_entries": manifest_entry_count,
            "selected_entries": selected_entry_count,
            "category": category,
        },
        "cases": list(cases),
        "totals": {
            "runs": len(ordered_items) + len(ordered_failures),
            "successes": len(ordered_items),
            "failures": len(ordered_failures),
        },
        "aggregates": aggregates,
        "items": ordered_items,
        "contact_sheets": ordered_sheets,
        "failures": ordered_failures,
    }


def _category_rank(category: str) -> int:
    """Keep voice before music in deterministic orderings."""
    return 0 if category == "voice" else 1


def _category_aggregate(
    items: Sequence[dict[str, Any]],
    failures: Sequence[dict[str, Any]],
    category: str,
) -> dict[str, Any]:
    """Build one category's totals, metric statistics and case/video breakdowns."""
    category_items = [item for item in items if item["category"] == category]
    category_failures = [failure for failure in failures if failure["category"] == category]
    return {
        "runs": len(category_items) + len(category_failures),
        "successes": len(category_items),
        "failures": len(category_failures),
        "metrics": _aggregate_metrics(category_items),
        "cases": _breakdown(category_items, category_failures, "case_id"),
        "videos": _breakdown(category_items, category_failures, "video_id"),
    }


def _breakdown(
    items: Sequence[dict[str, Any]],
    failures: Sequence[dict[str, Any]],
    key: str,
) -> dict[str, dict[str, Any]]:
    """Aggregate runs, failures and metrics by one grouping key."""
    keys = sorted({str(record[key]) for record in (*items, *failures)})
    breakdown: dict[str, dict[str, Any]] = {}
    for group_key in keys:
        group_items = [item for item in items if str(item[key]) == group_key]
        group_failures = [failure for failure in failures if str(failure[key]) == group_key]
        breakdown[group_key] = {
            "runs": len(group_items) + len(group_failures),
            "successes": len(group_items),
            "failures": len(group_failures),
            "metrics": _aggregate_metrics(group_items),
        }
    return breakdown


def _aggregate_metrics(items: Sequence[dict[str, Any]]) -> dict[str, dict[str, float | int]]:
    """Collect finite metric values and compute count, min, mean, max and worst."""
    aggregates: dict[str, dict[str, float | int]] = {}
    for name, path in _METRIC_PATHS:
        values = [
            value for value in (_lookup_metric(item, path) for item in items) if value is not None
        ]
        if not values:
            continue
        mean = math.fsum(values) / len(values)
        aggregates[name] = {
            "count": len(values),
            "min": round(min(values), 6),
            "mean": round(mean, 6),
            "max": round(max(values), 6),
            "worst": round(min(values), 6),
        }
    return aggregates


def _lookup_metric(item: Mapping[str, Any], path: Sequence[str]) -> float | None:
    """Read one finite numeric metric from a nested run-metrics mapping."""
    current: Any = item.get("metrics")
    for key in path:
        if not isinstance(current, Mapping):
            return None
        current = current.get(key)
    if isinstance(current, bool) or not isinstance(current, (int, float)):
        return None
    if not math.isfinite(float(current)):
        return None
    return float(current)


def render_markdown(report: Mapping[str, Any]) -> str:
    """Render a deterministic human-readable Markdown report."""
    lines = [
        "# Calibration sweep report",
        "",
        f"- OK: {str(report['ok']).lower()}",
        f"- Category filter: {report['filters']['category'] or 'all'}",
        f"- Split: {report['filters']['split'] or 'all'}",
        f"- Manifest entries: {report['corpus']['manifest_entries']}",
        f"- Selected corpus entries: {report['corpus']['selected_entries']}",
        f"- Runs: {report['totals']['runs']}",
        f"- Successes: {report['totals']['successes']}",
        f"- Failures: {report['totals']['failures']}",
        "",
        "## Aggregates by category",
        "",
    ]
    for category in _CATEGORIES:
        lines.extend(_category_markdown(category, report["aggregates"][category]))
    lines.extend(_sheets_markdown(report["contact_sheets"]))
    lines.extend(_failures_markdown(report["failures"]))
    return "\n".join(lines).rstrip() + "\n"


def _category_markdown(category: str, aggregate: Mapping[str, Any]) -> list[str]:
    """Render one category's counts, metrics, cases and videos."""
    lines = [
        f"### {category}",
        "",
        f"- Runs: {aggregate['runs']}",
        f"- Successes: {aggregate['successes']}",
        f"- Failures: {aggregate['failures']}",
        "",
        "| metric | count | min | mean | worst | max |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name in sorted(aggregate["metrics"]):
        stats = aggregate["metrics"][name]
        lines.append(
            f"| {name} | {stats['count']} | {stats['min']} | {stats['mean']} "
            f"| {stats['worst']} | {stats['max']} |"
        )
    lines.extend(["", "| case | runs | successes | failures |", "| --- | ---: | ---: | ---: |"])
    for case_id, stats in aggregate["cases"].items():
        lines.append(
            f"| {_cell(case_id)} | {stats['runs']} | {stats['successes']} | {stats['failures']} |"
        )
    lines.extend(["", "| video | runs | successes | failures |", "| --- | ---: | ---: | ---: |"])
    for video_id, stats in aggregate["videos"].items():
        lines.append(
            f"| {_cell(video_id)} | {stats['runs']} | {stats['successes']} | {stats['failures']} |"
        )
    lines.append("")
    return lines


def _sheets_markdown(sheets: Sequence[Mapping[str, Any]]) -> list[str]:
    """Render the contact-sheet index section."""
    lines = ["## Contact sheets", ""]
    if not sheets:
        lines.extend(["No contact sheets were produced.", ""])
        return lines
    for sheet in sheets:
        lines.append(
            f"- `{sheet['png']}` (map `{sheet['map']}`, {sheet['category']}, "
            f"case `{sheet['case_id']}`, video `{sheet['video_id']}`, "
            f"attempt {sheet['attempt']})"
        )
    lines.append("")
    return lines


def _failures_markdown(failures: Sequence[Mapping[str, Any]]) -> list[str]:
    """Render every saved failure with its rerun evidence pointers."""
    lines = ["## Failures", ""]
    if not failures:
        lines.extend(["No failures were recorded.", ""])
        return lines
    for failure in failures:
        error = failure["error"]
        lines.extend(
            [
                f"### `{failure['case_id']}` / `{failure['video_id']}` / "
                f"attempt {failure['attempt']}",
                "",
                f"- Category: {failure['category']}",
                f"- Code: {error['code']}",
                f"- Step: {error['step']}",
                f"- Message: {_cell(str(error['message']))}",
                f"- Failure file: `{failure['file']}`",
                f"- Rerun cases: `{failure['rerun_cases']}`",
                f"- Input: `{failure['input_path']}`",
                f"- Output: `{failure['output_path']}`",
            ]
        )
        if failure.get("ffmpeg_text"):
            lines.append(f"- FFmpeg: {_cell(str(failure['ffmpeg_text']))}")
        lines.append("")
    return lines


def _cell(value: str) -> str:
    """Escape one Markdown table cell or inline line."""
    return " ".join(value.replace("|", "\\|").splitlines())


def write_report(output_dir: Path, report: Mapping[str, Any]) -> None:
    """Write deterministic ``report.json`` and ``report.md`` files."""
    json_text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    (output_dir / "report.json").write_text(json_text, encoding="utf-8")
    (output_dir / "report.md").write_text(render_markdown(report), encoding="utf-8")
