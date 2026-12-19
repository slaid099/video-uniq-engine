"""Failure-evidence files persisted by the calibration stand."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from video_uniq_engine.schemas.calibration.models import CalibrationCase, CorpusEntry

__all__ = ["failure_info", "safe_segment", "write_failure_evidence"]

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
_MAX_SEGMENT_LENGTH = 80
_VALIDATE_CODES = frozenset(
    {
        "input_not_found",
        "output_directory_missing",
        "output_exists",
        "result_directory_missing",
        "result_exists",
        "result_conflict",
        "same_path",
        "unsupported_streams",
        "odd_dimensions",
        "invalid_video",
    }
)


def safe_segment(value: str) -> str:
    """Turn one identifier into a deterministic, filesystem-safe path segment."""
    raw = value.strip()
    cleaned = _UNSAFE_CHARS.sub("_", raw).strip("._-") or "item"
    if cleaned != raw:
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
        cleaned = f"{cleaned}-{digest}"
    if len(cleaned) > _MAX_SEGMENT_LENGTH:
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
        cleaned = f"{cleaned[: _MAX_SEGMENT_LENGTH - 9]}-{digest}"
    return cleaned


def failure_info(
    code: str,
    message: str,
    *,
    step: str | None = None,
    payload: object = None,
) -> dict[str, Any]:
    """Normalize one failure into code, step, message and FFmpeg excerpt."""
    resolved_step = step or _failure_step(code)
    ffmpeg_text = message if _mentions_ffmpeg(code, message) else None
    return {
        "code": code,
        "step": resolved_step,
        "message": message,
        "ffmpeg_text": ffmpeg_text,
        "result_payload": payload if isinstance(payload, dict) else None,
    }


def _failure_step(code: str) -> str:
    """Map an engine failure code onto the stand stage that produced it."""
    if code in _VALIDATE_CODES:
        return "validate"
    if code == "qc_failed" or code.startswith("qc_"):
        return "qc"
    if code == "effect_failed" or code.startswith("effect_"):
        return "effect"
    return "render"


def _mentions_ffmpeg(code: str, message: str) -> bool:
    """Return whether a failure message carries an FFmpeg log excerpt."""
    return (
        code.startswith("ffmpeg")
        or code in {"effect_failed", "qc_failed"}
        or "ffmpeg" in message.lower()
    )


def _path_strings(
    input_path: Path,
    output_path: Path,
    result_path: Path,
) -> dict[str, str]:
    """Return the three media paths serialized for evidence and reruns."""
    return {
        "input_path": str(input_path),
        "output_path": str(output_path),
        "result_path": str(result_path),
    }


def _evidence_documents(
    *,
    case: CalibrationCase,
    entry: CorpusEntry,
    attempt: int,
    profile_id: str,
    error_code: str,
    step: str,
    message: str,
    ffmpeg_text: str | None,
    input_path: Path,
    output_path: Path,
    result_path: Path,
    result_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build the failure record, rerun document and their relative paths."""
    relative_dir = (
        Path("failures")
        / entry.category
        / safe_segment(case.id)
        / f"{safe_segment(entry.id)}-attempt{attempt}"
    )
    failure_rel = (relative_dir / "failure.json").as_posix()
    rerun_rel = (relative_dir / "rerun-case.json").as_posix()
    rerun_document = {"cases": [{**case.model_dump(mode="json"), "attempts": [attempt]}]}
    paths = _path_strings(input_path, output_path, result_path)
    record: dict[str, Any] = {
        "schema_version": 1,
        "category": entry.category,
        "case_id": case.id,
        "video_id": entry.id,
        "video_path": entry.path,
        "attempt": attempt,
        "profile": profile_id,
        "error": {"code": error_code, "step": step, "message": message},
        "ffmpeg_text": ffmpeg_text,
        **paths,
        "render_result": result_payload,
        "file": failure_rel,
        "rerun_cases": rerun_rel,
        "rerun": {"cases": rerun_document, **paths},
    }
    return {
        "relative_dir": relative_dir,
        "failure_rel": failure_rel,
        "rerun_rel": rerun_rel,
        "record": record,
        "rerun_document": rerun_document,
    }


def _write_json(path: Path, payload: object) -> None:
    """Write one deterministic JSON document with a trailing newline."""
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def write_failure_evidence(
    output_root: Path,
    *,
    case: CalibrationCase,
    entry: CorpusEntry,
    attempt: int,
    profile_id: str,
    error_code: str,
    step: str,
    message: str,
    ffmpeg_text: str | None,
    input_path: Path,
    output_path: Path,
    result_path: Path,
    result_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    """Write a failure record and an exact rerun case spec under ``failures/``.

    Every failure gets its own directory containing ``failure.json`` with the
    error, paths and render result, plus ``rerun-case.json`` holding the exact
    single-attempt case spec accepted by the sweep ``--cases`` argument.

    Returns:
        The JSON-serializable failure summary embedded in the report.
    """
    documents = _evidence_documents(
        case=case,
        entry=entry,
        attempt=attempt,
        profile_id=profile_id,
        error_code=error_code,
        step=step,
        message=message,
        ffmpeg_text=ffmpeg_text,
        input_path=input_path,
        output_path=output_path,
        result_path=result_path,
        result_payload=result_payload,
    )
    directory = output_root / documents["relative_dir"]
    directory.mkdir(parents=True, exist_ok=True)
    _write_json(output_root / documents["rerun_rel"], documents["rerun_document"])
    record: dict[str, Any] = documents["record"]
    _write_json(output_root / documents["failure_rel"], record)
    return record
