"""Content ID baseline evaluation over calibration renders and judge verdicts."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.baseline_judge import (
    JudgeOutcome,
    parse_judge_command,
    run_judge,
)
from video_uniq_engine.calibration.evidence import safe_segment
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.calibration.models import CorpusEntry, CorpusManifest
from video_uniq_engine.schemas.job.models import RenderRequest
from video_uniq_engine.schemas.result.models import RenderResult

__all__ = [
    "BASELINE_SCHEMA_VERSION",
    "run_baseline",
    "baseline_markdown",
    "write_baseline",
]

BASELINE_SCHEMA_VERSION = 1
DEFAULT_APPROVALS_PATH = Path("calibration/approvals/v0.1.0.json")
_CATEGORIES = ("voice", "music")
_STATUSES = ("passed", "failed", "unverified", "judge_error")


@dataclass(frozen=True)
class _CopyArtifact:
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
class _ComparisonTarget:
    """Pair of copy artifacts to judge."""

    kind: str
    left: _CopyArtifact
    right: _CopyArtifact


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


def _resolve_profiles(profiles: Sequence[str] | None, approvals_path: Path) -> list[str]:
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


def _prepare_output_dir(output_dir: Path) -> Path:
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
                "output_dir_invalid", f"cannot create output dir {output_dir}: {exc}"
            ) from exc
    return resolved


def _select_entries(
    manifest: CorpusManifest,
    corpus_dir: Path,
    category: str | None,
) -> list[CorpusEntry]:
    """Filter manifest entries by optional category."""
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


def _guard_from_result(result: RenderResult | Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract guard fields from a RenderResult without recomputing QC."""
    if result is None:
        return {"qc_passed": None, "checks": []}
    record = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(result)
    qc = record.get("qc")
    if not isinstance(qc, dict):
        return {"qc_passed": None, "checks": []}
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
    return {"qc_passed": qc.get("passed"), "checks": normalized}


def _timings_from_result(result: RenderResult | Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract render timings from a RenderResult."""
    if result is None:
        return {}
    record = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(result)
    timings = record.get("timings_ms")
    if isinstance(timings, dict):
        return dict(timings)
    return {}


def _artifact_name(video_id: str, profile_id: str, copy_index: int, attempt: int) -> str:
    """Build the deterministic stem for rendered copy artifacts."""
    video = safe_segment(video_id)
    profile = safe_segment(profile_id)
    return f"{video}-{profile}-copy{copy_index}-attempt{attempt}"


def _render_copies(
    entries: Sequence[CorpusEntry],
    corpus_dir: Path,
    profiles: Sequence[str],
    copies: int,
    output_dir: Path,
    renderer: Callable[[RenderRequest], Any],
    errors: list[dict[str, Any]],
) -> list[_CopyArtifact]:
    """Render every selected video/profile/copy combination."""
    artifacts: list[_CopyArtifact] = []
    for entry in entries:
        original = (corpus_dir / entry.path).resolve()
        for profile_id in profiles:
            for copy_index in range(copies):
                stem = _artifact_name(entry.id, profile_id, copy_index, 0)
                output_path = output_dir / "outputs" / f"{stem}.mp4"
                result_path = output_dir / "results" / f"{stem}.json"
                output_path.parent.mkdir(parents=True, exist_ok=True)
                result_path.parent.mkdir(parents=True, exist_ok=True)
                request = RenderRequest(
                    profile=profile_id,
                    input=original,
                    output=output_path,
                    result=result_path,
                    copy_index=copy_index,
                    attempt=0,
                )
                started = time.perf_counter()
                failure: tuple[str, str] | None = None
                try:
                    returncode = renderer(request)
                except EngineError as exc:
                    failure = (exc.code, exc.message)
                    returncode = 1
                except Exception as exc:  # noqa: BLE001 - record render failures
                    failure = ("internal_error", f"{type(exc).__name__}: {exc}")
                    returncode = 1
                elapsed = round((time.perf_counter() - started) * 1000.0, 3)
                record: Any = None
                if result_path.is_file():
                    try:
                        record = json.loads(result_path.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError, ValueError):
                        record = None
                if failure is None:
                    status = record.get("status") if isinstance(record, dict) else None
                    if returncode != 0 or status != "completed":
                        error = record.get("error") if isinstance(record, dict) else None
                        code = "render_failed"
                        message = f"renderer exited with code {returncode}"
                        if isinstance(error, dict):
                            code = str(error.get("code") or code)
                            message = str(error.get("message") or message)
                        failure = (code, message)
                    elif not output_path.is_file():
                        failure = (
                            "output_missing",
                            f"renderer reported completion without output: {output_path}",
                        )
                if failure is not None:
                    errors.append(
                        {
                            "stage": "render",
                            "video_id": entry.id,
                            "profile_id": profile_id,
                            "copy_index": copy_index,
                            "attempt": 0,
                            "code": failure[0],
                            "message": failure[1],
                        }
                    )
                    continue
                guard = _guard_from_result(record)
                timings = _timings_from_result(record)
                timings.setdefault("total_ms", elapsed)
                artifacts.append(
                    _CopyArtifact(
                        video_id=entry.id,
                        category=entry.category,
                        profile_id=profile_id,
                        copy_index=copy_index,
                        attempt=0,
                        output=str(output_path.relative_to(output_dir)),
                        result=str(result_path.relative_to(output_dir)),
                        guard=guard,
                        render_timings_ms=timings,
                    )
                )
    return artifacts


def _load_renders(
    renders_dir: Path,
    manifest_entries: Sequence[CorpusEntry],
    entries: Sequence[CorpusEntry],
    profiles: Sequence[str],
) -> list[_CopyArtifact]:
    """Load existing sweep outputs from ``--renders-dir`` without mutation."""
    report_path = renders_dir / "report.json"
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise EngineError("renders_invalid", f"report.json not found: {report_path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise EngineError("renders_invalid", f"cannot read {report_path}: {exc}") from exc
    items = report.get("items") if isinstance(report, dict) else None
    if not isinstance(items, list):
        raise EngineError("renders_invalid", "report.json has no items list")
    known_videos = {entry.id: entry for entry in manifest_entries}
    selected_video_ids = {entry.id for entry in entries}
    profile_set = set(profiles)
    parsed: list[tuple[dict[str, Any], Path, Path, Any]] = []
    for raw in items:
        if not isinstance(raw, dict):
            raise EngineError("renders_invalid", "report item must be an object")
        video_id = raw.get("video_id")
        profile_id = raw.get("profile_id", raw.get("profile"))
        if video_id not in known_videos:
            raise EngineError("renders_invalid", f"unknown video_id in renders: {video_id!r}")
        if not isinstance(profile_id, str) or not profile_id:
            raise EngineError("renders_invalid", f"invalid profile in renders: {profile_id!r}")
        if video_id not in selected_video_ids or profile_id not in profile_set:
            continue
        attempt = raw.get("attempt", 0)
        if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 0:
            raise EngineError(
                "renders_invalid", "render item attempt must be a non-negative integer"
            )
        explicit_copy = raw.get("copy_index")
        if explicit_copy is not None and (
            not isinstance(explicit_copy, int)
            or isinstance(explicit_copy, bool)
            or explicit_copy < 0
        ):
            raise EngineError("renders_invalid", "render item copy_index must be an integer")
        output_rel = raw.get("output")
        result_rel = raw.get("result")
        if not isinstance(output_rel, str) or not isinstance(result_rel, str):
            raise EngineError("renders_invalid", "render item requires output and result paths")
        output_path = renders_dir / output_rel
        result_path = renders_dir / result_rel
        if not output_path.is_file():
            raise EngineError("renders_invalid", f"render output missing: {output_path}")
        if not result_path.is_file():
            raise EngineError("renders_invalid", f"render result missing: {result_path}")
        try:
            record = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise EngineError("renders_invalid", f"cannot read {result_path}: {exc}") from exc
        parsed.append((raw, output_path, result_path, record))
    parsed.sort(
        key=lambda item: (
            str(item[0].get("profile_id", item[0].get("profile"))),
            str(item[0].get("video_id")),
            int(item[0].get("attempt", 0)),
            int(item[0].get("copy_index", 0)),
            str(item[0].get("output")),
        )
    )
    next_index: dict[tuple[str, str], int] = {}
    artifacts: list[_CopyArtifact] = []
    for raw, output_path, result_path, record in parsed:
        video_id = str(raw["video_id"])
        profile_id = str(raw.get("profile_id", raw.get("profile")))
        key = (profile_id, video_id)
        explicit_copy = raw.get("copy_index")
        if explicit_copy is None:
            copy_index = next_index.get(key, 0)
            next_index[key] = copy_index + 1
        else:
            copy_index = int(explicit_copy)
        attempt = int(raw.get("attempt", 0))
        artifacts.append(
            _CopyArtifact(
                video_id=video_id,
                category=known_videos[video_id].category,
                profile_id=profile_id,
                copy_index=copy_index,
                attempt=attempt,
                output=str(output_path.resolve()),
                result=str(result_path.resolve()),
                guard=_guard_from_result(record),
                render_timings_ms=_timings_from_result(record),
            )
        )
    if not artifacts:
        raise EngineError("renders_invalid", "renders-dir report has no successful items")
    return artifacts


def _build_comparisons(artifacts: Sequence[_CopyArtifact]) -> list[_ComparisonTarget]:
    """Group copies by ``(profile_id, video_id)`` and build ordered pairs."""
    grouped: dict[tuple[str, str], list[_CopyArtifact]] = {}
    for artifact in artifacts:
        grouped.setdefault((artifact.profile_id, artifact.video_id), []).append(artifact)
    targets: list[_ComparisonTarget] = []
    for key in sorted(grouped):
        group = sorted(grouped[key], key=lambda item: (item.copy_index, item.attempt))
        for artifact in group:
            targets.append(_ComparisonTarget("original_vs_copy", artifact, artifact))
        for left_index in range(len(group)):
            for right_index in range(left_index + 1, len(group)):
                left = group[left_index]
                right = group[right_index]
                if left.copy_index == right.copy_index:
                    continue
                targets.append(_ComparisonTarget("copy_vs_copy", left, right))
    return targets


def _compare_pair(
    target: _ComparisonTarget,
    original_path: Path,
    output_dir: Path | None,
    judge_cmd: Sequence[str],
    timeout_s: float,
    judge: Callable[..., JudgeOutcome],
) -> dict[str, Any]:
    """Judge one comparison and assemble its report item."""
    left = target.left
    if target.kind == "original_vs_copy":
        left_path = original_path
        right_path = _artifact_path(left.output, output_dir)
        candidate = left
    else:
        left_path = _artifact_path(left.output, output_dir)
        right_path = _artifact_path(target.right.output, output_dir)
        candidate = target.right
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
        "verdict": {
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
        },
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


def _artifact_path(path_text: str, output_dir: Path | None) -> Path:
    """Resolve an artifact path stored relative to the render root."""
    candidate = Path(path_text)
    if candidate.is_absolute() or output_dir is None:
        return candidate.resolve()
    return (output_dir / candidate).resolve()


def _aggregate(items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate verdict statuses and failure codes by profile/category."""
    by_profile: dict[str, dict[str, Any]] = {}
    by_category: dict[str, dict[str, Any]] = {}
    failure_codes: dict[str, int] = {}

    def _bucket(container: dict[str, dict[str, Any]], key: str) -> dict[str, Any]:
        return container.setdefault(
            key,
            {
                "comparisons": 0,
                "passed": 0,
                "failed": 0,
                "unverified": 0,
                "judge_errors": 0,
                "failure_codes": {},
            },
        )

    for item in items:
        profile_bucket = _bucket(by_profile, str(item["profile_id"]))
        category_bucket = _bucket(by_category, str(item["category"]))
        status = str(item["verdict"]["status"])
        for bucket in (profile_bucket, category_bucket):
            bucket["comparisons"] += 1
            if status == "passed":
                bucket["passed"] += 1
            elif status == "failed":
                bucket["failed"] += 1
            elif status == "unverified":
                bucket["unverified"] += 1
            else:
                bucket["judge_errors"] += 1
        for failure in item["verdict"]["failures"]:
            code = str(failure["code"])
            failure_codes[code] = failure_codes.get(code, 0) + 1
            for bucket in (profile_bucket, category_bucket):
                codes = bucket["failure_codes"]
                codes[code] = codes.get(code, 0) + 1
    return {
        "by_profile": {key: by_profile[key] for key in sorted(by_profile)},
        "by_category": {key: by_category[key] for key in sorted(by_category)},
        "failure_codes": {key: failure_codes[key] for key in sorted(failure_codes)},
    }


def _totals(
    items: Sequence[Mapping[str, Any]],
    errors: Sequence[Mapping[str, Any]],
) -> dict[str, int]:
    """Compute top-level comparison and guard counters."""
    passed = sum(1 for item in items if item["verdict"]["status"] == "passed")
    failed = sum(1 for item in items if item["verdict"]["status"] == "failed")
    unverified = sum(1 for item in items if item["verdict"]["status"] == "unverified")
    judge_errors = sum(1 for item in items if item["verdict"]["status"] == "judge_error")
    qc_passed = sum(1 for item in items if item["guard"].get("qc_passed") is True)
    qc_failed = sum(1 for item in items if item["guard"].get("qc_passed") is False)
    return {
        "comparisons": len(items),
        "passed": passed,
        "failed": failed,
        "unverified": unverified,
        "judge_errors": judge_errors,
        "render_errors": len(errors),
        "qc_passed": qc_passed,
        "qc_failed": qc_failed,
    }


def _judge_metadata(items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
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


def run_baseline(
    manifest: CorpusManifest,
    corpus_dir: Path,
    output_dir: Path,
    *,
    approvals_path: Path = DEFAULT_APPROVALS_PATH,
    profiles: Sequence[str] | None = None,
    copies: int = 3,
    renders_dir: Path | None = None,
    judge_cmd: str = "content-id",
    timeout_s: float = 120.0,
    category: str | None = None,
    renderer: Callable[[RenderRequest], Any] | None = None,
    judge: Callable[..., JudgeOutcome] = run_judge,
) -> dict[str, Any]:
    """Evaluate current approved profiles through an external Content ID judge."""
    if copies < 1:
        raise EngineError("invalid_copies", "--copies must be a positive integer")
    if timeout_s <= 0:
        raise EngineError("invalid_timeout", "--timeout must be positive")
    try:
        judge_argv = parse_judge_command(judge_cmd)
    except ValueError as exc:
        raise EngineError("invalid_judge_cmd", str(exc)) from exc
    selected_profiles = _resolve_profiles(profiles, approvals_path)
    entries = _select_entries(manifest, corpus_dir, category)
    if renders_dir is not None and renders_dir.resolve() == output_dir.resolve():
        raise EngineError("output_dir_conflict", "--renders-dir must differ from --output-dir")
    output_root = _prepare_output_dir(output_dir)
    errors: list[dict[str, Any]] = []
    if renders_dir is not None:
        artifacts = _load_renders(renders_dir, manifest.entries, entries, selected_profiles)
    else:
        if renderer is None:
            from video_uniq_engine.render.service import run_render_request

            renderer = run_render_request
        artifacts = _render_copies(
            entries,
            corpus_dir,
            selected_profiles,
            copies,
            output_root,
            renderer,
            errors,
        )
    targets = _build_comparisons(artifacts)
    entry_map = {entry.id: entry for entry in entries}
    items: list[dict[str, Any]] = []
    for target in targets:
        original_path = (corpus_dir / entry_map[target.left.video_id].path).resolve()
        path_root = output_root if renders_dir is None else renders_dir.resolve()
        items.append(
            _compare_pair(
                target,
                original_path,
                path_root,
                judge_argv,
                timeout_s,
                judge,
            )
        )
    items.sort(
        key=lambda item: (
            str(item["profile_id"]),
            str(item["video_id"]),
            str(item["kind"]),
            int(item["copy_index"]),
            int(item.get("candidate_copy_index", -1)),
            int(item["attempt"]),
            int(item.get("candidate_attempt", 0)),
        )
    )
    unverified = [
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
    totals = _totals(items, errors)
    expected_renders = len(entries) * len(selected_profiles) * copies
    renders_complete = renders_dir is not None or len(artifacts) == expected_renders
    ok = (
        not errors
        and renders_complete
        and len(items) > 0
        and totals["unverified"] == 0
        and totals["judge_errors"] == 0
    )
    judge_metadata = _judge_metadata(items)
    single_version = (
        judge_metadata["judge_versions"][0] if len(judge_metadata["judge_versions"]) == 1 else None
    )
    report: dict[str, Any] = {
        "schema_version": BASELINE_SCHEMA_VERSION,
        "ok": ok,
        "judge_version": single_version,
        "judge": {
            "command": judge_cmd,
            "arguments": judge_argv,
            "timeout_s": timeout_s,
            **judge_metadata,
        },
        "filters": {
            "profiles": selected_profiles,
            "copies": copies,
            "category": category,
            "renders_dir": str(renders_dir.resolve()) if renders_dir is not None else None,
        },
        "corpus": {
            "entries": [entry.id for entry in entries],
            "selected_entries": len(entries),
        },
        "totals": totals,
        "aggregates": _aggregate(items),
        "items": items,
        "errors": errors,
        "unverified": unverified,
    }
    write_baseline(output_root, report)
    return report


def baseline_markdown(report: Mapping[str, Any]) -> str:
    """Render a deterministic concise Markdown baseline summary."""
    totals = report["totals"]
    judge = report["judge"]
    lines = [
        "# Content ID baseline",
        "",
        f"- OK: {str(report['ok']).lower()}",
        f"- Judge versions: {', '.join(judge['judge_versions']) or 'none'}",
        f"- Category filter: {report['filters']['category'] or 'all'}",
        f"- Copies: {report['filters']['copies']}",
        f"- Profiles: {', '.join(report['filters']['profiles'])}",
        f"- Comparisons: {totals['comparisons']}",
        f"- Passed: {totals['passed']}",
        f"- Failed: {totals['failed']}",
        f"- Unverified: {totals['unverified']}",
        f"- Judge errors: {totals['judge_errors']}",
        f"- Render errors: {totals['render_errors']}",
        f"- QC passed: {totals['qc_passed']}",
        f"- QC failed: {totals['qc_failed']}",
        "",
        "## Failure codes",
        "",
    ]
    failure_codes = report["aggregates"]["failure_codes"]
    if failure_codes:
        lines.extend(["| code | count |", "| --- | ---: |"])
        for code, count in failure_codes.items():
            lines.append(f"| {_cell(code)} | {count} |")
    else:
        lines.append("No failure codes were observed.")
    lines.extend(
        [
            "",
            "## Profiles",
            "",
            "| profile | comparisons | passed | failed | unverified | judge_errors |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for profile_id, stats in report["aggregates"]["by_profile"].items():
        lines.append(
            f"| {_cell(profile_id)} | {stats['comparisons']} | {stats['passed']} "
            f"| {stats['failed']} | {stats['unverified']} | {stats['judge_errors']} |"
        )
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
    return "\n".join(lines).rstrip() + "\n"


def _cell(value: str) -> str:
    """Escape one Markdown table cell."""
    return " ".join(value.replace("|", "\\|").splitlines())


def write_baseline(output_dir: Path, report: Mapping[str, Any]) -> None:
    """Write deterministic ``baseline.json`` and ``baseline.md`` files."""
    json_text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    (output_dir / "baseline.json").write_text(json_text, encoding="utf-8")
    (output_dir / "baseline.md").write_text(baseline_markdown(report), encoding="utf-8")
