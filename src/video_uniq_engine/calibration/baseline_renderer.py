"""Render-mode artifact production for the Content ID baseline."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.baseline_common import (
    artifact_name,
    guard_from_result,
    timings_from_result,
)
from video_uniq_engine.calibration.baseline_loader import (
    file_size,
    load_renders,
    validate_output_cap,
)
from video_uniq_engine.calibration.evidence import failure_info
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.calibration.models import (
    CopyArtifact,
    CorpusEntry,
    CorpusManifest,
    RendersResult,
)
from video_uniq_engine.schemas.job.models import RenderRequest
from video_uniq_engine.schemas.qc.models import (
    DEFAULT_MAX_OUTPUT_BYTES,
    output_size_verdict,
    size_details,
)

__all__ = [
    "load_artifacts",
    "read_result",
    "render_copies",
    "render_failure_info",
    "size_rejection",
]


def read_result(path: Path) -> dict[str, Any] | None:
    """Read a render result JSON document, returning ``None`` when unreadable."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _render_failure(returncode: int, record: Any, output_path: Path) -> tuple[str, str] | None:
    """Translate a renderer exit code and result payload into a failure tuple."""
    if returncode == 0:
        status = record.get("status") if isinstance(record, dict) else None
        if status != "completed":
            error = record.get("error") if isinstance(record, dict) else None
            code = (
                str(error.get("code") or "render_failed")
                if isinstance(error, dict)
                else "render_failed"
            )
            message = (
                str(error.get("message") or "renderer did not report completion")
                if isinstance(error, dict)
                else f"renderer reported status {status!r}"
            )
            return code, message
        if not output_path.is_file():
            return "output_missing", f"renderer reported completion without output: {output_path}"
        return None
    error = record.get("error") if isinstance(record, dict) else None
    if isinstance(error, dict):
        return (
            str(error.get("code") or "render_failed"),
            str(error.get("message") or f"renderer exited with code {returncode}"),
        )
    return "render_failed", f"renderer exited with code {returncode}"


def render_failure_info(payload: dict[str, Any] | None, returncode: int) -> dict[str, Any]:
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


def _execute_render(
    request: RenderRequest,
    output_path: Path,
    result_path: Path,
    renderer: Callable[[RenderRequest], Any],
) -> tuple[Any, float, tuple[str, str] | None]:
    """Run one renderer call and collect its record, elapsed time and failure."""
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
    record = read_result(result_path)
    if failure is None:
        failure = _render_failure(returncode, record, output_path)
    return record, elapsed, failure


def _error_entry(
    entry: CorpusEntry,
    profile_id: str,
    copy_index: int,
    failure: tuple[str, str],
) -> dict[str, Any]:
    """Build one deterministic render error record."""
    return {
        "stage": "render",
        "video_id": entry.id,
        "profile_id": profile_id,
        "copy_index": copy_index,
        "attempt": 0,
        "code": failure[0],
        "message": failure[1],
    }


def _render_one(
    entry: CorpusEntry,
    profile_id: str,
    copy_index: int,
    original: Path,
    output_root: Path,
    renderer: Callable[[RenderRequest], Any],
    overlay_manifest: Path | None = None,
    max_output_bytes: int | None = None,
) -> tuple[CopyArtifact | None, dict[str, Any] | None]:
    """Render one copy and return its artifact or error record."""
    stem = artifact_name(entry.id, profile_id, copy_index, 0)
    output_path = output_root / "outputs" / f"{stem}.mp4"
    result_path = output_root / "results" / f"{stem}.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "profile": profile_id,
        "input": original,
        "output": output_path,
        "result": result_path,
        "copy_index": copy_index,
        "attempt": 0,
        "overlay_manifest": overlay_manifest,
    }
    if max_output_bytes is not None:
        payload["max_output_bytes"] = max_output_bytes
    request = RenderRequest(**payload)
    record, elapsed, failure = _execute_render(request, output_path, result_path, renderer)
    if failure is not None:
        return None, _error_entry(entry, profile_id, copy_index, failure)
    cap = DEFAULT_MAX_OUTPUT_BYTES if max_output_bytes is None else max_output_bytes
    source = "default" if max_output_bytes is None else "external"
    oversize = size_rejection(output_path, file_size(original), cap, source)
    if oversize is not None:
        return None, _error_entry(entry, profile_id, copy_index, oversize)
    timings = timings_from_result(record)
    timings.setdefault("total", elapsed)
    artifact = CopyArtifact(
        video_id=entry.id,
        category=entry.category,
        profile_id=profile_id,
        copy_index=copy_index,
        attempt=0,
        output=str(output_path.resolve()),
        result=str(result_path.resolve()),
        guard=guard_from_result(record),
        render_timings_ms=timings,
    )
    return artifact, None


def render_copies(
    entries: Sequence[CorpusEntry],
    corpus_dir: Path,
    profiles: Sequence[str],
    copies: int,
    output_root: Path,
    renderer: Callable[[RenderRequest], Any],
    overlay_manifest: Path | None = None,
    max_output_bytes: int | None = None,
) -> tuple[list[CopyArtifact], list[dict[str, Any]]]:
    """Render every selected video/profile/copy combination."""
    explicit = validate_output_cap(max_output_bytes)
    artifacts: list[CopyArtifact] = []
    errors: list[dict[str, Any]] = []
    for entry in entries:
        original = (corpus_dir / entry.path).resolve()
        for profile_id in profiles:
            for copy_index in range(copies):
                artifact, error = _render_one(
                    entry,
                    profile_id,
                    copy_index,
                    original,
                    output_root,
                    renderer,
                    overlay_manifest=overlay_manifest,
                    max_output_bytes=explicit,
                )
                if artifact is not None:
                    artifacts.append(artifact)
                if error is not None:
                    errors.append(error)
    return artifacts, errors


def size_rejection(
    output_path: Path,
    source_size_bytes: int | None,
    max_output_bytes: int,
    max_output_bytes_source: str,
) -> tuple[str, str] | None:
    """Reject a rendered file at or above ``min(M, 2 * S)``.

    A rejected file is deleted so a caller can never pick it up later. The
    message carries the actual size, source size, cap, limit, ratio and cap
    source so the failure is self-explaining.
    """
    facts, code = output_size_verdict(
        actual_size_bytes=file_size(output_path),
        source_size_bytes=source_size_bytes,
        max_output_bytes=max_output_bytes,
        max_output_bytes_source=max_output_bytes_source,
    )
    if code is None:
        return None
    _discard(output_path)
    return code, size_details(facts)


def _discard(path: Path) -> None:
    """Delete a rejected output without masking the size failure."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return


def load_artifacts(
    manifest: CorpusManifest,
    corpus_dir: Path,
    entries: Sequence[CorpusEntry],
    selected_profiles: Sequence[str],
    output_root: Path,
    *,
    copies: int,
    renders_dir: Path | None,
    explicit_profiles: bool,
    renderer: Callable[[RenderRequest], Any],
    overlay_manifest: Path | None = None,
    max_output_bytes: int | None = None,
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
            max_output_bytes=max_output_bytes,
        )
    artifacts, errors = render_copies(
        entries,
        corpus_dir,
        selected_profiles,
        copies,
        output_root,
        renderer,
        overlay_manifest=overlay_manifest,
        max_output_bytes=max_output_bytes,
    )
    return RendersResult(
        artifacts=artifacts,
        errors=errors,
        effective_profiles=list(selected_profiles),
        sweep_mode=False,
    )
