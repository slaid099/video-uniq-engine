"""Execution of one calibration case/video/attempt combination."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.evidence import (
    failure_info,
    safe_segment,
    write_failure_evidence,
)
from video_uniq_engine.calibration.sheets import source_timestamps
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.schemas.calibration.models import CalibrationCase, CorpusEntry
from video_uniq_engine.schemas.job.models import RenderRequest

__all__ = ["run_combination"]

_Renderer = Callable[[RenderRequest], int]
_Measurer = Callable[[Path, Path], dict[str, Any]]
_SheetBuilder = Callable[..., dict[str, Any]]


@dataclass(frozen=True)
class _Combination:
    """Paths and identifiers of one case/video/attempt run."""

    output_root: Path
    case: CalibrationCase
    entry: CorpusEntry
    attempt: int
    profile_id: str
    input_path: Path
    output_path: Path
    result_path: Path
    output_rel: str
    result_rel: str


def run_combination(
    case: CalibrationCase,
    entry: CorpusEntry,
    attempt: int,
    profile: Profile,
    corpus_dir: Path,
    output_root: Path,
    *,
    overlay_manifest: Path | None = None,
    contact_sheets: bool = True,
    renderer: _Renderer,
    measurer: _Measurer,
    sheet_builder: _SheetBuilder,
) -> dict[str, Any]:
    """Run one combination, returning success evidence or a saved failure record.

    Render, measurement and contact-sheet stages are independent seams. Any
    engine or unexpected exception is recorded as a failure with rerun
    evidence instead of aborting the sweep. Contact sheets are skipped when
    ``contact_sheets`` is false.
    """
    context = _prepare_combination(case, entry, attempt, profile, corpus_dir, output_root)
    request = RenderRequest(
        schema_version=2,
        input=context.input_path,
        output=context.output_path,
        profile=profile.id,
        copy_index=0,
        attempt=attempt,
        result=context.result_path,
        overlay_manifest=(overlay_manifest.resolve() if overlay_manifest is not None else None),
    )
    payload, failure = _render_step(renderer, request, context)
    if failure is not None:
        return {"failure": _save_failure(context, failure)}
    metrics, failure = _measure_step(measurer, context)
    if failure is not None:
        return {"failure": _save_failure(context, failure)}
    sheet_entry: dict[str, Any] | None = None
    if contact_sheets:
        sheet_entry, failure = _sheet_step(sheet_builder, context)
        if failure is not None:
            return {"failure": _save_failure(context, failure)}
    assert metrics is not None
    item = _success_item(context, payload, metrics, sheet_entry)
    return {"item": item, "sheet": sheet_entry}


def _prepare_combination(
    case: CalibrationCase,
    entry: CorpusEntry,
    attempt: int,
    profile: Profile,
    corpus_dir: Path,
    output_root: Path,
) -> _Combination:
    """Create output directories and absolute paths for one combination."""
    case_slug = safe_segment(case.id)
    video_slug = safe_segment(entry.id)
    output_rel = f"outputs/{entry.category}/{case_slug}/{video_slug}-attempt{attempt}.mp4"
    result_rel = f"results/{entry.category}/{case_slug}/{video_slug}-attempt{attempt}.json"
    output_path = output_root / output_rel
    result_path = output_root / result_rel
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.parent.mkdir(parents=True, exist_ok=True)
    return _Combination(
        output_root=output_root,
        case=case,
        entry=entry,
        attempt=attempt,
        profile_id=profile.id,
        input_path=corpus_dir / entry.path,
        output_path=output_path,
        result_path=result_path,
        output_rel=output_rel,
        result_rel=result_rel,
    )


def _render_step(
    renderer: _Renderer,
    request: RenderRequest,
    context: _Combination,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Run the production renderer and translate its outcome into failure info."""
    try:
        returncode = renderer(request)
    except EngineError as exc:
        return None, failure_info(exc.code, exc.message)
    except Exception as exc:
        return None, failure_info(
            "internal_error",
            f"{type(exc).__name__}: {exc}",
            step="render",
        )
    payload = _read_result(context.result_path)
    completed = (
        returncode == 0 and isinstance(payload, dict) and payload.get("status") == "completed"
    )
    if not completed:
        return payload, _render_failure(payload, returncode)
    if not context.output_path.is_file():
        return payload, failure_info(
            "output_missing",
            f"renderer reported completion without output: {context.output_path}",
            step="validate",
        )
    return payload, None


def _render_failure(payload: dict[str, Any] | None, returncode: int) -> dict[str, Any]:
    """Extract the engine error from a failed or unreadable render result."""
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        code = str(error.get("code") or "render_failed")
        message = str(error.get("message") or "render failed")
        return failure_info(code, message, payload=payload)
    return failure_info(
        "render_failed",
        f"renderer exited with {returncode} without a completed result",
        payload=payload,
    )


def _read_result(path: Path) -> dict[str, Any] | None:
    """Read a render result JSON document, returning ``None`` when unreadable."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _measure_step(
    measurer: _Measurer,
    context: _Combination,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Run the artifact measurer and catch engine or unexpected failures."""
    try:
        metrics = measurer(context.input_path, context.output_path)
    except EngineError as exc:
        return None, failure_info(exc.code, exc.message, step="measure")
    except Exception as exc:
        return None, failure_info(
            "measurement_failed",
            f"{type(exc).__name__}: {exc}",
            step="measure",
        )
    if not isinstance(metrics, dict):
        return None, failure_info(
            "measurement_failed",
            "metrics measurement did not return a JSON object",
            step="measure",
        )
    return metrics, None


def _sheet_step(
    sheet_builder: _SheetBuilder,
    context: _Combination,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Build one contact sheet, write its JSON cell map and return its index."""
    entry = context.entry
    png_rel = (
        f"contact_sheets/{entry.category}/{safe_segment(context.case.id)}/"
        f"{safe_segment(entry.id)}-attempt{context.attempt}.png"
    )
    map_rel = f"{png_rel}.json"
    png_path = context.output_root / png_rel
    try:
        cell_map = sheet_builder(
            context.input_path,
            context.output_path,
            png_path,
            category=entry.category,
            case_id=context.case.id,
            video_id=entry.id,
            attempt=context.attempt,
        )
        if not png_path.is_file():
            raise EngineError("contact_sheet_failed", f"sheet builder wrote no PNG: {png_path}")
        if not isinstance(cell_map, dict):
            raise EngineError("contact_sheet_failed", "sheet builder did not return a cell map")
    except EngineError as exc:
        return None, failure_info(exc.code, exc.message, step="contact_sheet")
    except Exception as exc:
        return None, failure_info(
            "contact_sheet_failed",
            f"{type(exc).__name__}: {exc}",
            step="contact_sheet",
        )
    map_path = context.output_root / map_rel
    map_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.write_text(
        json.dumps(cell_map, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return {
        "category": entry.category,
        "case_id": context.case.id,
        "video_id": entry.id,
        "attempt": context.attempt,
        "png": png_rel,
        "map": map_rel,
        "timestamps_s": source_timestamps(cell_map),
    }, None


def _success_item(
    context: _Combination,
    payload: dict[str, Any] | None,
    metrics: dict[str, Any],
    sheet_entry: dict[str, Any] | None,
) -> dict[str, Any]:
    """Assemble the deterministic report item of one successful combination."""
    entry = context.entry
    return {
        "status": "ok",
        "category": entry.category,
        "case_id": context.case.id,
        "video_id": entry.id,
        "video_path": entry.path,
        "attempt": context.attempt,
        "profile": context.profile_id,
        "seed": payload.get("seed") if isinstance(payload, dict) else None,
        "output": context.output_rel,
        "result": context.result_rel,
        "contact_sheet": (
            {"png": sheet_entry["png"], "map": sheet_entry["map"]}
            if sheet_entry is not None
            else None
        ),
        "metrics": metrics,
    }


def _save_failure(
    context: _Combination,
    info: dict[str, Any],
) -> dict[str, Any]:
    """Persist one failure record and rerun spec under the output directory."""
    return write_failure_evidence(
        context.output_root,
        case=context.case,
        entry=context.entry,
        attempt=context.attempt,
        profile_id=context.profile_id,
        error_code=str(info["code"]),
        step=str(info["step"]),
        message=str(info["message"]),
        ffmpeg_text=str(info["ffmpeg_text"]) if info.get("ffmpeg_text") is not None else None,
        input_path=context.input_path,
        output_path=context.output_path,
        result_path=context.result_path,
        result_payload=(
            info.get("result_payload") if isinstance(info.get("result_payload"), dict) else None
        ),
    )
