"""Calibration corpus manifest loading and verification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.calibration.models import CorpusEntry, CorpusManifest
from video_uniq_engine.schemas.common.validation import format_validation_error

__all__ = ["load_manifest", "verify_corpus"]

_CHUNK_SIZE = 1024 * 1024


def load_manifest(path: Path) -> CorpusManifest:
    """Load and validate a corpus manifest JSON document.

    Raises:
        EngineError: ``manifest_not_found`` for a missing file,
            ``manifest_unreadable`` for an IO error and ``invalid_manifest``
            for malformed JSON or schema violations.
    """
    if not path.is_file():
        raise EngineError("manifest_not_found", f"manifest file not found: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EngineError(
            "manifest_unreadable",
            f"cannot read manifest file: {exc.strerror or exc}",
        ) from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise EngineError("invalid_manifest", f"manifest is not valid JSON: {exc.msg}") from exc
    try:
        return CorpusManifest.model_validate(payload)
    except ValidationError as exc:
        raise EngineError("invalid_manifest", format_validation_error(exc)) from exc


def verify_corpus(manifest: CorpusManifest, corpus_dir: Path) -> dict[str, Any]:
    """Check every manifest entry against the corpus on disk.

    A missing file, byte-size mismatch or SHA-256 mismatch marks the summary
    ``ok`` false. Extra files outside the manifest are reported as warnings
    and never fail verification.
    """
    root = Path(corpus_dir)
    entries = sorted(manifest.entries, key=lambda entry: entry.path)
    files = [_verify_entry(entry, root) for entry in entries]
    known_paths = {entry.path for entry in entries}
    extra_files = _extra_files(root, known_paths)
    categories = {"voice": 0, "music": 0}
    for entry in entries:
        categories[entry.category] += 1
    mismatches = [item for item in files if not item["ok"]]
    return {
        "schema_version": 1,
        "ok": not mismatches,
        "corpus_dir": str(root),
        "checked": len(files),
        "verified": len(files) - len(mismatches),
        "categories": categories,
        "files": files,
        "mismatches": mismatches,
        "extra_files": extra_files,
        "warnings": [{"code": "extra_file", "path": path} for path in extra_files],
    }


def _verify_entry(entry: CorpusEntry, root: Path) -> dict[str, Any]:
    """Verify one manifest entry and return its deterministic result row."""
    result: dict[str, Any] = {
        "id": entry.id,
        "path": entry.path,
        "category": entry.category,
        "expected_bytes": entry.bytes,
        "expected_sha256": entry.sha256,
        "ok": False,
    }
    path = root / entry.path
    if not path.is_file():
        result["reason"] = "missing_file"
        return result
    try:
        actual_bytes = path.stat().st_size
    except OSError as exc:
        result["reason"] = "unreadable_file"
        result["error"] = exc.strerror or str(exc)
        return result
    if actual_bytes != entry.bytes:
        result["reason"] = "bytes_mismatch"
        result["bytes"] = actual_bytes
        return result
    try:
        actual_sha256 = _sha256_file(path)
    except OSError as exc:
        result["reason"] = "unreadable_file"
        result["error"] = exc.strerror or str(exc)
        return result
    if actual_sha256 != entry.sha256:
        result["reason"] = "sha256_mismatch"
        result["bytes"] = actual_bytes
        result["sha256"] = actual_sha256
        return result
    result["ok"] = True
    result["bytes"] = actual_bytes
    result["sha256"] = actual_sha256
    return result


def _sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extra_files(root: Path, known_paths: set[str]) -> list[str]:
    """Return sorted relative paths of files that the manifest does not name."""
    if not root.is_dir():
        return []
    extras: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if relative not in known_paths:
            extras.append(relative)
    return sorted(extras)
