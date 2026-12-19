"""Atomic output and result publication with exclusive-create semantics."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.result.models import RenderResult

__all__ = [
    "create_json_temp",
    "create_temp",
    "publish_exclusive",
    "sha256_file",
    "write_json_exclusive",
    "write_result",
]

_HASH_CHUNK = 1024 * 1024


def sha256_file(path: Path, *, step: str = "probe") -> str:
    """Return the SHA-256 hex digest of a file.

    Raises:
        EngineError: When the file cannot be read.
    """
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(_HASH_CHUNK), b""):
                digest.update(chunk)
    except OSError as exc:
        raise EngineError(
            "read_failed", f"cannot read {path.name}: {exc.strerror or exc}", step
        ) from exc
    return digest.hexdigest()


def create_temp(target: Path, suffix: str = ".tmp.mp4") -> Path:
    """Create an empty unique temporary file next to the target path."""
    try:
        descriptor, name = tempfile.mkstemp(
            prefix=f".{target.stem}.",
            suffix=suffix,
            dir=target.parent,
        )
    except OSError as exc:
        raise EngineError(
            "temp_create_failed", f"cannot create temporary file: {exc}", "render"
        ) from exc
    os.close(descriptor)
    return Path(name)


def create_json_temp(target: Path) -> Path:
    """Create an empty unique temporary JSON file next to the target path."""
    try:
        descriptor, name = tempfile.mkstemp(
            prefix=f".{target.stem}.",
            suffix=".tmp.json",
            dir=target.parent,
        )
    except OSError as exc:
        raise EngineError(
            "result_write_failed", f"cannot create temporary result: {exc}", "result"
        ) from exc
    os.close(descriptor)
    return Path(name)


def write_result(path: Path, result: RenderResult) -> None:
    """Write a result document atomically and never overwrite an existing file."""
    write_json_exclusive(path, result.model_dump(mode="json"))


def write_json_exclusive(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON through a temporary file and publish it without overwriting."""
    temporary = create_json_temp(path)
    try:
        try:
            with temporary.open("w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
        except (OSError, TypeError) as exc:
            raise EngineError(
                "result_write_failed", f"cannot write result: {exc}", "result"
            ) from exc
        publish_exclusive(
            temporary,
            path,
            exists_code="result_exists",
            failure_code="result_write_failed",
            step="result",
        )
    finally:
        temporary.unlink(missing_ok=True)


def publish_exclusive(
    temporary: Path,
    target: Path,
    *,
    exists_code: str,
    failure_code: str,
    step: str | None = None,
) -> None:
    """Publish a finished temporary file under ``target`` without replacing it."""
    resolved_step = step or (
        "result"
        if {exists_code, failure_code} <= {"result_exists", "result_write_failed"}
        else "publish"
    )
    try:
        os.link(temporary, target)
    except FileExistsError as exc:
        raise EngineError(exists_code, f"target already exists: {target}", resolved_step) from exc
    except OSError as exc:
        raise EngineError(
            failure_code, f"cannot publish {target.name}: {exc}", resolved_step
        ) from exc
