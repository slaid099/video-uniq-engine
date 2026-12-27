"""Calibration sweep runner across corpus videos, cases and attempts."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.baseline_loader import validate_output_cap
from video_uniq_engine.calibration.cases import build_case_profile
from video_uniq_engine.calibration.measure import measure_artifacts
from video_uniq_engine.calibration.report import build_report, write_report
from video_uniq_engine.calibration.runner import run_combination
from video_uniq_engine.calibration.sheets import create_contact_sheet
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import Profile, register_profile
from video_uniq_engine.render.service import run_render_request
from video_uniq_engine.schemas.calibration.models import (
    CalibrationCase,
    CorpusEntry,
    CorpusManifest,
)
from video_uniq_engine.schemas.job.models import RenderRequest
from video_uniq_engine.utils import ffmpeg

__all__ = ["run_sweep"]

_Renderer = Callable[[RenderRequest], int]
_Measurer = Callable[[Path, Path], dict[str, Any]]
_SheetBuilder = Callable[..., dict[str, Any]]
_Preflight = Callable[[], None]


def _preflight_media_tools() -> None:
    """Fail clearly before any output write when FFmpeg or FFprobe is missing."""
    ffmpeg.ffmpeg_binary()
    ffmpeg.ffprobe_binary()


def run_sweep(
    manifest: CorpusManifest,
    corpus_dir: Path,
    cases: Sequence[CalibrationCase],
    output_dir: Path,
    *,
    category: str | None = None,
    split: str | None = None,
    video_id: str | None = None,
    contact_sheets: bool = True,
    overlay_manifest: Path | None = None,
    max_output_bytes: int | None = None,
    renderer: _Renderer = run_render_request,
    measurer: _Measurer = measure_artifacts,
    sheet_builder: _SheetBuilder = create_contact_sheet,
    preflight: _Preflight = _preflight_media_tools,
) -> dict[str, Any]:
    """Run every case, video and attempt and write reports under ``output_dir``.

    Preflight and case validation run before the output directory is created,
    so a missing FFmpeg or an invalid case cannot leave a partial report. An
    existing non-empty output directory is rejected instead of overwritten.

    Args:
        manifest: Validated corpus manifest.
        corpus_dir: Root directory holding the relative manifest paths.
        cases: Validated case recipes.
        output_dir: New or empty destination directory for all stand outputs.
        category: Optional category filter, ``voice`` or ``music``.
        split: Optional corpus split filter, ``tune`` or ``heldout``.
        video_id: Optional exact corpus entry id filter.
        contact_sheets: Build contact sheets and write their index when true.
        max_output_bytes: Optional external output byte cap; ``None`` keeps the
            engine default and is not passed into a render request.
        renderer: Production render entry point seam used by tests.
        measurer: Artifact-measurement seam used by tests.
        sheet_builder: Contact-sheet seam used by tests.
        preflight: FFmpeg availability check, injectable in unit tests.

    Returns:
        The deterministic report dictionary also written to ``report.json``.

    Raises:
        EngineError: Preflight, validation, output-directory, or write failure.
    """
    entries = _select_entries(manifest, category, split=split, video_id=video_id)
    explicit_max = validate_output_cap(max_output_bytes)
    preflight()
    ordered_cases = sorted(cases, key=lambda item: item.id)
    profiles = {case.id: build_case_profile(case) for case in ordered_cases}
    output_root = _prepare_output_dir(output_dir, contact_sheets=contact_sheets)
    items, failures, sheets = _run_matrix(
        entries,
        ordered_cases,
        profiles,
        corpus_dir.resolve(),
        output_root,
        overlay_manifest=(overlay_manifest.resolve() if overlay_manifest is not None else None),
        max_output_bytes=explicit_max,
        contact_sheets=contact_sheets,
        renderer=renderer,
        measurer=measurer,
        sheet_builder=sheet_builder,
    )
    if contact_sheets:
        _write_sheet_index(output_root, sheets)
    report = build_report(
        manifest_entry_count=len(manifest.entries),
        selected_entry_count=len(entries),
        cases=[case.model_dump(mode="json") for case in ordered_cases],
        items=items,
        failures=failures,
        sheets=sheets,
        category=category,
        split=split,
    )
    write_report(output_root, report)
    return report


def _select_entries(
    manifest: CorpusManifest,
    category: str | None,
    split: str | None = None,
    video_id: str | None = None,
) -> list[CorpusEntry]:
    """Select manifest entries in deterministic category/path order."""
    entries = sorted(
        manifest.entries,
        key=lambda entry: (0 if entry.category == "voice" else 1, entry.path),
    )
    entries = [entry for entry in entries if category is None or entry.category == category]
    entries = [entry for entry in entries if split is None or entry.split == split]
    if video_id is None:
        return entries
    selected = [entry for entry in entries if entry.id == video_id]
    if not selected:
        raise EngineError(
            "video_id_not_found",
            f"no corpus entry matches video id under the selected filters: {video_id}",
        )
    return selected


def _prepare_output_dir(path: Path, *, contact_sheets: bool = True) -> Path:
    """Create a new output directory or accept an existing empty one only."""
    target = path.resolve()
    if target.exists():
        if not target.is_dir():
            raise EngineError(
                "output_dir_invalid",
                f"output path is not a directory: {target}",
            )
        if any(target.iterdir()):
            raise EngineError(
                "output_dir_not_empty",
                f"output directory is not empty: {target}",
            )
    else:
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise EngineError(
                "output_dir_invalid",
                f"cannot create output directory: {exc.strerror or exc}",
            ) from exc
    directories = ("failures", "contact_sheets") if contact_sheets else ("failures",)
    for name in directories:
        (target / name).mkdir(exist_ok=True)
    return target


def _run_matrix(
    entries: Sequence[CorpusEntry],
    cases: Sequence[CalibrationCase],
    profiles: dict[str, Profile],
    corpus_dir: Path,
    output_root: Path,
    *,
    overlay_manifest: Path | None = None,
    max_output_bytes: int | None = None,
    contact_sheets: bool = True,
    renderer: _Renderer,
    measurer: _Measurer,
    sheet_builder: _SheetBuilder,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Iterate cases, entries and attempts without letting one failure stop the run."""
    for profile in profiles.values():
        register_profile(profile)
    items: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    sheets: list[dict[str, Any]] = []
    for case in cases:
        profile = profiles[case.id]
        for entry in entries:
            for attempt in sorted(set(case.attempts)):
                outcome = run_combination(
                    case,
                    entry,
                    attempt,
                    profile,
                    corpus_dir,
                    output_root,
                    overlay_manifest=overlay_manifest,
                    max_output_bytes=max_output_bytes,
                    contact_sheets=contact_sheets,
                    renderer=renderer,
                    measurer=measurer,
                    sheet_builder=sheet_builder,
                )
                if "item" in outcome:
                    items.append(outcome["item"])
                    if outcome["sheet"] is not None:
                        sheets.append(outcome["sheet"])
                else:
                    failures.append(outcome["failure"])
    return items, failures, sheets


def _write_sheet_index(
    output_root: Path,
    sheets: Sequence[dict[str, Any]],
) -> None:
    """Write the deterministic contact-sheet index file."""
    ordered = sorted(
        sheets,
        key=lambda sheet: (
            str(sheet["case_id"]),
            0 if sheet["category"] == "voice" else 1,
            str(sheet["video_id"]),
            int(sheet["attempt"]),
        ),
    )
    payload = {"schema_version": 1, "sheets": ordered}
    path = output_root / "contact_sheets" / "index.json"
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
