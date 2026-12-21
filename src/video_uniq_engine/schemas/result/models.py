"""Result schema written to the JSON manifest after a render (version 2)."""

from __future__ import annotations

import math
from typing import Any, Literal, Self

from pydantic import Field, model_validator

from video_uniq_engine.schemas.common.models import StrictModel
from video_uniq_engine.schemas.qc.models import QcProfile

__all__ = [
    "AppliedEffect",
    "ErrorInfo",
    "ErrorStep",
    "OverlayReport",
    "QcCheck",
    "QcReport",
    "RenderResult",
    "Segment",
    "TimingsMs",
]


class Segment(StrictModel):
    """A rendered segment in the source timeline."""

    start: float
    end: float
    speed: float

    @model_validator(mode="after")
    def _check_segment(self) -> Self:
        """Require a forward, non-empty segment with a valid ``atempo`` speed."""
        if not (math.isfinite(self.start) and math.isfinite(self.end)):
            raise ValueError("segment boundaries must be finite")
        if not self.start < self.end:
            raise ValueError("segment requires start < end")
        if not 0.5 <= self.speed <= 2.0:
            raise ValueError("segment speed must stay within 0.5..2.0")
        return self


class QcCheck(StrictModel):
    """One named quality-control check.

    A check is ``pass``, ``warn``, ``fail`` or ``skip``. A skip always names
    its machine-readable reason, so an unavailable optional metric can never
    hide the absence of a check. ``metrics`` carries the measured numbers that
    produced the status into the v2 manifest.
    """

    name: str
    status: Literal["pass", "warn", "fail", "skip"]
    details: str
    reason: str | None = None
    metrics: dict[str, float | int | str | bool | None] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_skip_reason(self) -> Self:
        """Require a machine-readable reason on every skipped check."""
        if self.status == "skip" and not self.reason:
            raise ValueError("skipped check requires a machine-readable reason")
        return self


class QcReport(StrictModel):
    """Aggregated quality-control outcome.

    ``passed`` is false only when a check fails; a warning or an explicitly
    reasoned skip is not a technical defect. ``profile`` stores the exact
    expectations that produced the report, so a manifest is reproducible.
    """

    passed: bool
    checks: tuple[QcCheck, ...]
    suspicious_timestamps: tuple[float, ...]
    profile: QcProfile | None = None


class TimingsMs(StrictModel):
    """Stage timings of one render run, in milliseconds."""

    probe: int = Field(ge=0)
    render: int = Field(ge=0)
    qc: int = Field(ge=0)
    total: int = Field(ge=0)


ErrorStep = Literal[
    "validate",
    "probe",
    "plan",
    "render",
    "qc",
    "publish",
    "result",
    "internal",
]


class ErrorInfo(StrictModel):
    """Machine-readable failure category, message, step and retryability."""

    code: str
    message: str
    retryable: bool
    step: ErrorStep


class AppliedEffect(StrictModel):
    """One profile effect and its exact parameters inside a result document.

    An applied effect never carries a reason. A skipped effect always carries
    a machine-readable reason, so no skip can happen silently.
    """

    name: str
    params: dict[str, Any]
    applied: bool
    reason: str | None = None

    @model_validator(mode="after")
    def _check_reason(self) -> Self:
        """Require a reason exactly when the effect was not applied."""
        if self.applied and self.reason is not None:
            raise ValueError("applied effect cannot carry a reason")
        if not self.applied and not self.reason:
            raise ValueError("skipped effect requires a machine-readable reason")
        return self


class OverlayReport(StrictModel):
    """External overlay manifest digest and deterministic selection outcome."""

    manifest_sha256: str
    decision: Literal["apply", "skip"]
    reason: str | None = None
    asset_id: str | None = None
    asset_sha256: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class RenderResult(StrictModel):
    """Result document written after a render, always schema version 2."""

    schema_version: Literal[2] = 2
    status: Literal["completed", "failed"]
    engine_version: str
    engine_commit: str = Field(min_length=1)
    input_path: str | None = Field(default=None, min_length=1)
    output_path: str | None = Field(default=None, min_length=1)
    repeat_command: str | None = Field(default=None, min_length=1)
    ffmpeg_version: str | None = None
    profile: str | None = None
    recipe_version: str | None = None
    copy_index: int | None = None
    attempt: int | None = None
    seed: int | None = None
    source_sha256: str | None = None
    output_sha256: str | None = None
    duration_before: float | None = None
    duration_after: float | None = None
    expected_duration: float | None = None
    source_start: float | None = None
    source_duration: float | None = None
    expected_frame_count: int | None = None
    expected_fps: float | None = None
    expected_audio_duration: float | None = None
    expected_audio_streams: int | None = None
    expected_audio_sample_rate: int | None = None
    expected_audio_channels: int | None = None
    expected_audio_channel_layout: str | None = None
    actual_frame_count: int | None = None
    actual_fps: float | None = None
    actual_audio_duration: float | None = None
    actual_audio_sample_rate: int | None = None
    actual_audio_channels: int | None = None
    actual_audio_channel_layout: str | None = None
    frame_map: tuple[int, ...] | None = None
    time_map_digest: str | None = None
    segments: tuple[Segment, ...] | None = None
    filter_complex: str | None = None
    params: dict[str, Any] | None = None
    overlay: OverlayReport | None = None
    effects: tuple[AppliedEffect, ...] = ()
    qc: QcReport | None = None
    timings_ms: TimingsMs
    error: ErrorInfo | None = None

    @model_validator(mode="after")
    def _check_status_payload(self) -> Self:
        """Keep completed results complete and failed results explainable."""
        if self.status == "failed" and self.error is None:
            raise ValueError("failed result requires error")
        if self.status == "completed":
            self._check_completed()
        return self

    def _check_completed(self) -> None:
        """Require every v2 render field on a completed result."""
        required = (
            self.engine_commit,
            self.input_path,
            self.output_path,
            self.repeat_command,
            self.ffmpeg_version,
            self.profile,
            self.recipe_version,
            self.copy_index,
            self.attempt,
            self.seed,
            self.source_sha256,
            self.output_sha256,
            self.duration_before,
            self.duration_after,
            self.expected_duration,
            self.filter_complex,
            self.params,
            self.qc,
        )
        if any(value is None for value in required):
            raise ValueError("completed result requires all render fields")
        if not self.effects:
            raise ValueError("completed result requires at least one effect")
        if self.qc is not None and not self.qc.passed:
            raise ValueError("completed result requires a passing QC report")
        if self.error is not None:
            raise ValueError("completed result cannot carry an error")
