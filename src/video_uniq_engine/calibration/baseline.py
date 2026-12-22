"""Content ID baseline evaluation over calibration renders and judge verdicts."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.baseline_common import (
    BASELINE_SCHEMA_VERSION,
    DEFAULT_APPROVALS_PATH,
    load_approvals,
    prepare_output_dir,
    resolve_profiles,
    select_entries,
)
from video_uniq_engine.calibration.baseline_compare import build_comparisons, compare_pair
from video_uniq_engine.calibration.baseline_judge import parse_judge_command, run_judge
from video_uniq_engine.calibration.baseline_loader import load_renders
from video_uniq_engine.calibration.baseline_renderer import render_copies
from video_uniq_engine.calibration.baseline_report import (
    baseline_markdown,
    build_report,
    totals,
    write_baseline,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.calibration.models import (
    ComparisonTarget,
    CorpusEntry,
    CorpusManifest,
    JudgeOutcome,
    RendersResult,
)
from video_uniq_engine.schemas.job.models import RenderRequest

__all__ = [
    "BASELINE_SCHEMA_VERSION",
    "DEFAULT_APPROVALS_PATH",
    "baseline_markdown",
    "load_approvals",
    "run_baseline",
    "write_baseline",
]


def _validate_options(copies: int, timeout_s: float, judge_cmd: str) -> list[str]:
    """Validate copies, timeout and judge command before any rendering."""
    if copies < 1:
        raise EngineError("invalid_copies", "--copies must be a positive integer")
    if not math.isfinite(timeout_s) or timeout_s <= 0:
        raise EngineError("invalid_timeout", "--timeout must be a finite positive number")
    try:
        return parse_judge_command(judge_cmd)
    except ValueError as exc:
        raise EngineError("invalid_judge_cmd", str(exc)) from exc


def _load_artifacts(
    manifest: CorpusManifest,
    corpus_dir: Path,
    entries: Sequence[CorpusEntry],
    selected_profiles: Sequence[str],
    output_root: Path,
    *,
    copies: int,
    renders_dir: Path | None,
    explicit_profiles: bool,
    renderer: Callable[[RenderRequest], Any] | None,
    overlay_manifest: Path | None = None,
) -> RendersResult:
    """Produce artifacts from render mode or load them from renders-dir."""
    if renders_dir is not None:
        return load_renders(
            renders_dir,
            manifest.entries,
            entries,
            selected_profiles,
            copies,
            explicit_profiles=explicit_profiles,
        )
    effective_renderer: Callable[[RenderRequest], Any]
    if renderer is not None:
        effective_renderer = renderer
    else:
        from video_uniq_engine.render.service import run_render_request

        effective_renderer = run_render_request
    artifacts, errors = render_copies(
        entries,
        corpus_dir,
        selected_profiles,
        copies,
        output_root,
        effective_renderer,
        overlay_manifest=overlay_manifest,
    )
    return RendersResult(
        artifacts=artifacts,
        errors=errors,
        effective_profiles=list(selected_profiles),
        sweep_mode=False,
    )


def _judge_targets(
    targets: Sequence[ComparisonTarget],
    entries: Sequence[CorpusEntry],
    corpus_dir: Path,
    judge_argv: Sequence[str],
    timeout_s: float,
    judge: Callable[..., JudgeOutcome],
) -> list[dict[str, Any]]:
    """Judge every comparison target and return sorted report items."""
    entry_map = {entry.id: entry for entry in entries}
    items: list[dict[str, Any]] = []
    for target in targets:
        original = (corpus_dir / entry_map[target.left.video_id].path).resolve()
        items.append(compare_pair(target, original, judge_argv, timeout_s, judge))
    items.sort(
        key=lambda item: (
            str(item["profile_id"]),
            str(item["video_id"]),
            str(item["kind"]),
            int(item["copy_index"]),
            int(item["candidate_copy_index"]),
            int(item["attempt"]),
            int(item["candidate_attempt"]),
        )
    )
    return items


@dataclass(frozen=True)
class _Prepared:
    """Validated inputs, options and paths shared across one baseline run."""

    judge_argv: list[str]
    explicit_profiles: bool
    selected_profiles: list[str]
    entries: list[CorpusEntry]
    output_root: Path
    copies: int
    renders_dir: Path | None
    judge_cmd: str
    timeout_s: float
    category: str | None
    split: str | None
    overlay_manifest: Path | None = None


def _finish_run(
    prepared: _Prepared,
    loaded: RendersResult,
    items: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Compute totals/ok, assemble the report and write both output files."""
    errors = list(loaded.errors)
    totals_block = totals(items, errors)
    expected_renders = len(prepared.entries) * len(prepared.selected_profiles) * prepared.copies
    renders_complete = prepared.renders_dir is not None or len(loaded.artifacts) == expected_renders
    ok = (
        not errors
        and renders_complete
        and len(items) > 0
        and totals_block["unverified"] == 0
        and totals_block["judge_errors"] == 0
    )
    filters = {
        "profiles": (
            loaded.effective_profiles
            if prepared.renders_dir is not None
            else prepared.selected_profiles
        ),
        "copies": prepared.copies,
        "category": prepared.category,
        "split": prepared.split,
        "renders_dir": (
            str(prepared.renders_dir.resolve()) if prepared.renders_dir is not None else None
        ),
    }
    report = build_report(
        ok=ok,
        judge_cmd=prepared.judge_cmd,
        judge_argv=prepared.judge_argv,
        timeout_s=prepared.timeout_s,
        filters=filters,
        entries=prepared.entries,
        totals_block=totals_block,
        items=items,
        errors=errors,
    )
    write_baseline(prepared.output_root, report)
    return report


def _prepare_run(
    manifest: CorpusManifest,
    corpus_dir: Path,
    output_dir: Path,
    *,
    approvals_path: Path,
    profiles: Sequence[str] | None,
    copies: int,
    renders_dir: Path | None,
    judge_cmd: str,
    timeout_s: float,
    category: str | None,
    split: str | None = None,
    overlay_manifest: Path | None = None,
) -> _Prepared:
    """Validate options, inputs and output directory before rendering."""
    judge_argv = _validate_options(copies, timeout_s, judge_cmd)
    selected_profiles = resolve_profiles(profiles, approvals_path)
    entries = select_entries(manifest, corpus_dir, category, split=split)
    if renders_dir is not None and output_dir.resolve().is_relative_to(renders_dir.resolve()):
        raise EngineError("output_dir_conflict", "--renders-dir must differ from --output-dir")
    return _Prepared(
        judge_argv=judge_argv,
        explicit_profiles=profiles is not None,
        selected_profiles=selected_profiles,
        entries=entries,
        output_root=prepare_output_dir(output_dir),
        copies=copies,
        renders_dir=renders_dir,
        judge_cmd=judge_cmd,
        timeout_s=timeout_s,
        category=category,
        split=split,
        overlay_manifest=(overlay_manifest.resolve() if overlay_manifest is not None else None),
    )


def _load_and_judge(
    manifest: CorpusManifest,
    corpus_dir: Path,
    prepared: _Prepared,
    renderer: Callable[[RenderRequest], Any] | None,
    judge: Callable[..., JudgeOutcome],
) -> tuple[RendersResult, list[dict[str, Any]]]:
    """Load or render artifacts and judge every resulting comparison."""
    loaded = _load_artifacts(
        manifest,
        corpus_dir,
        prepared.entries,
        prepared.selected_profiles,
        prepared.output_root,
        copies=prepared.copies,
        renders_dir=prepared.renders_dir,
        explicit_profiles=prepared.explicit_profiles,
        renderer=renderer,
        overlay_manifest=prepared.overlay_manifest,
    )
    targets = build_comparisons(loaded.artifacts)
    items = _judge_targets(
        targets,
        prepared.entries,
        corpus_dir,
        prepared.judge_argv,
        prepared.timeout_s,
        judge,
    )
    return loaded, items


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
    split: str | None = None,
    overlay_manifest: Path | None = None,
    renderer: Callable[[RenderRequest], Any] | None = None,
    judge: Callable[..., JudgeOutcome] = run_judge,
) -> dict[str, Any]:
    """Evaluate approved profiles through an external Content ID judge."""
    prepared = _prepare_run(
        manifest,
        corpus_dir,
        output_dir,
        approvals_path=approvals_path,
        profiles=profiles,
        copies=copies,
        renders_dir=renders_dir,
        judge_cmd=judge_cmd,
        timeout_s=timeout_s,
        category=category,
        split=split,
        overlay_manifest=overlay_manifest,
    )
    loaded, items = _load_and_judge(manifest, corpus_dir, prepared, renderer, judge)
    return _finish_run(prepared, loaded, items)
