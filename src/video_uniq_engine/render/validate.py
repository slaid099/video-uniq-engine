"""Job/request loading and pre-render validation."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from pydantic import ValidationError

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.common.validation import format_validation_error
from video_uniq_engine.schemas.job.models import Job, RenderRequest
from video_uniq_engine.schemas.media.models import MediaInfo

__all__ = [
    "load_job",
    "load_request",
    "validate_paths",
    "validate_render_paths",
    "validate_source",
]


def load_job(path: Path) -> Job:
    """Load and validate a legacy render job from JSON.

    Raises:
        EngineError: When the file is missing, unreadable, not JSON or does not
            match the job schema.
    """
    if not path.is_file():
        raise EngineError("job_not_found", f"job file not found: {path}", "validate")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EngineError(
            "job_unreadable",
            f"cannot read job file: {exc.strerror or exc}",
            "validate",
        ) from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise EngineError("invalid_job", f"job is not valid JSON: {exc.msg}", "validate") from exc
    try:
        return Job.model_validate(payload)
    except ValidationError as exc:
        raise EngineError("invalid_job", format_validation_error(exc), "validate") from exc


def load_request(payload: Mapping[str, object]) -> RenderRequest:
    """Build a production request from CLI arguments.

    Raises:
        EngineError: With the permanent ``invalid_job`` code when an argument
            is missing, not an absolute path, not an integer or out of range.
    """
    try:
        return RenderRequest.model_validate(payload)
    except ValidationError as exc:
        raise EngineError("invalid_job", format_validation_error(exc), "validate") from exc


def validate_paths(job: Job, result_path: Path) -> None:
    """Reject unsafe legacy job targets before any render work."""
    _validate_paths(job.input, job.output, result_path)


def validate_render_paths(
    input_path: Path,
    output_path: Path,
    result_path: Path,
    *,
    allow_existing: bool = False,
) -> None:
    """Reject unsafe production request targets before any render work."""
    _validate_paths(input_path, output_path, result_path, allow_existing=allow_existing)


def _validate_paths(
    input_path: Path,
    output_path: Path,
    result_path: Path,
    *,
    allow_existing: bool = False,
) -> None:
    """Apply the shared path contract to one input, output and result."""
    if not input_path.is_file():
        raise EngineError("input_not_found", f"input file not found: {input_path}", "validate")
    if input_path.resolve() == output_path.resolve():
        raise EngineError("same_path", "input and output paths must differ", "validate")
    if not output_path.parent.is_dir():
        raise EngineError(
            "output_directory_missing",
            f"output directory does not exist: {output_path.parent}",
            "validate",
        )
    if not allow_existing and output_path.exists():
        raise EngineError("output_exists", f"output already exists: {output_path}", "validate")
    if not allow_existing and result_path.exists():
        raise EngineError("result_exists", f"result already exists: {result_path}", "validate")
    if not result_path.parent.is_dir():
        raise EngineError(
            "result_directory_missing",
            f"result directory does not exist: {result_path.parent}",
            "validate",
        )
    if result_path.resolve() in {input_path.resolve(), output_path.resolve()}:
        raise EngineError(
            "result_conflict", "result path conflicts with input or output", "validate"
        )


def validate_source(source: MediaInfo, *, allow_odd: bool = False) -> None:
    """Reject unsupported streams, odd dimensions and unusable timing.

    ``allow_odd`` is set only when a planned geometry effect normalizes the
    frame to even dimensions, so the legacy segment-speed path keeps rejecting
    odd sources before FFmpeg runs.
    """
    if source.video_streams != 1:
        raise EngineError(
            "unsupported_streams",
            f"expected exactly one video stream, found {source.video_streams}",
            "probe",
        )
    if source.audio_streams > 1:
        raise EngineError(
            "unsupported_streams",
            f"expected at most one audio stream, found {source.audio_streams}",
            "probe",
        )
    if source.other_streams > 0:
        raise EngineError(
            "unsupported_streams",
            f"input has {source.other_streams} unsupported non-media stream(s)",
            "probe",
        )
    if not allow_odd and (source.display_width % 2 != 0 or source.display_height % 2 != 0):
        raise EngineError(
            "odd_dimensions",
            f"odd frame size {source.display_width}x{source.display_height} is not supported",
            "probe",
        )
    if source.duration <= 0 or source.timeline_duration <= 0:
        raise EngineError("invalid_video", "video duration must be positive", "probe")
