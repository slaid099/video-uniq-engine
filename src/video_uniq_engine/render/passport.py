"""Run passport helpers: engine commit identity and replay commands."""

from __future__ import annotations

import os
import shlex
from pathlib import Path

__all__ = ["engine_commit", "legacy_repeat_command", "production_repeat_command"]

_COMMIT_ENV = "VIDEO_UNIQ_ENGINE_COMMIT"


def engine_commit() -> str:
    """Return the build commit from the environment or ``unknown``."""
    value = os.environ.get(_COMMIT_ENV, "").strip()
    return value or "unknown"


def production_repeat_command(
    *,
    input_path: str,
    output_path: str,
    profile: str,
    copy_index: int,
    attempt: int,
    result_path: str,
    seed: int | None,
    overlay_manifest: str | None = None,
    max_output_bytes: int | None = None,
) -> str:
    """Build the shell-safe production command that repeats one run."""
    args = ["video-uniq-engine", "render"]
    if seed is not None:
        args.extend(["--seed", str(seed)])
    if overlay_manifest is not None:
        args.extend(["--overlay-manifest", overlay_manifest])
    if max_output_bytes is not None:
        args.extend(["--max-output-bytes", str(max_output_bytes)])
    args.extend(
        [
            "--input",
            input_path,
            "--output",
            output_path,
            "--profile",
            profile,
            "--copy-index",
            str(copy_index),
            "--attempt",
            str(attempt),
            "--result",
            result_path,
        ]
    )
    return shlex.join(args)


def legacy_repeat_command(job_path: Path, result_path: Path) -> str:
    """Build the shell-safe legacy v1 job replay command."""
    return shlex.join(
        [
            "video-uniq-engine",
            "render",
            "--job",
            str(job_path),
            "--result",
            str(result_path),
        ]
    )
