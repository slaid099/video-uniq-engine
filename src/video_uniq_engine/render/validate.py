"""Job loading and pre-render validation."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.job.models import Job
from video_uniq_engine.schemas.media.models import MediaInfo

__all__ = ["load_job", "validate_paths", "validate_source"]


def load_job(path: Path) -> Job:
    """Load and validate a render job from JSON.

    Raises:
        EngineError: When the file is missing, unreadable, not JSON or does not
            match the job schema.
    """
    if not path.is_file():
        raise EngineError("job_not_found", f"job file not found: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EngineError("job_unreadable", f"cannot read job file: {exc.strerror or exc}") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise EngineError("invalid_job", f"job is not valid JSON: {exc.msg}") from exc
    try:
        return Job.model_validate(payload)
    except ValidationError as exc:
        raise EngineError("invalid_job", _format_validation_error(exc)) from exc


def _format_validation_error(error: ValidationError) -> str:
    """Flatten a Pydantic validation error into one safe message."""
    parts: list[str] = []
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"]) or "<root>"
        parts.append(f"{location}: {item['msg']}")
    return "; ".join(parts)


def validate_paths(job: Job, result_path: Path) -> None:
    """Reject missing inputs, existing targets and conflicting paths."""
    if not job.input.is_file():
        raise EngineError("input_not_found", f"input file not found: {job.input}")
    if job.input.resolve() == job.output.resolve():
        raise EngineError("same_path", "input and output paths must differ")
    if not job.output.parent.is_dir():
        raise EngineError(
            "output_directory_missing",
            f"output directory does not exist: {job.output.parent}",
        )
    if job.output.exists():
        raise EngineError("output_exists", f"output already exists: {job.output}")
    if result_path.exists():
        raise EngineError("result_exists", f"result already exists: {result_path}")
    if not result_path.parent.is_dir():
        raise EngineError(
            "result_directory_missing",
            f"result directory does not exist: {result_path.parent}",
        )
    resolved_result = result_path.resolve()
    if resolved_result in {job.input.resolve(), job.output.resolve()}:
        raise EngineError("result_conflict", "result path conflicts with input or output")


def validate_source(source: MediaInfo) -> None:
    """Reject unsupported streams, odd dimensions and unusable timing."""
    if source.video_streams != 1:
        raise EngineError(
            "unsupported_streams",
            f"expected exactly one video stream, found {source.video_streams}",
        )
    if source.audio_streams > 1:
        raise EngineError(
            "unsupported_streams",
            f"expected at most one audio stream, found {source.audio_streams}",
        )
    if source.other_streams > 0:
        raise EngineError(
            "unsupported_streams",
            f"input has {source.other_streams} unsupported non-media stream(s)",
        )
    if source.width % 2 != 0 or source.height % 2 != 0:
        raise EngineError(
            "odd_dimensions",
            f"odd frame size {source.width}x{source.height} is not supported",
        )
    if source.duration <= 0 or source.timeline_duration <= 0:
        raise EngineError("invalid_video", "video duration must be positive")
