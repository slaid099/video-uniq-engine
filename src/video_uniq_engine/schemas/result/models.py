"""Result schemas written to the JSON manifest after a render."""

from __future__ import annotations

import math
from typing import Literal, Self

from pydantic import Field, model_validator

from video_uniq_engine.schemas.common.models import StrictModel
from video_uniq_engine.schemas.job.models import SegmentSpeedParams

__all__ = [
    "ErrorInfo",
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
    """One named quality-control check."""

    name: str
    status: Literal["pass", "warn", "fail"]
    details: str


class QcReport(StrictModel):
    """Aggregated quality-control outcome."""

    passed: bool
    checks: tuple[QcCheck, ...]
    suspicious_timestamps: tuple[float, ...]


class TimingsMs(StrictModel):
    """Stage timings of one render run, in milliseconds."""

    probe: int = Field(ge=0)
    render: int = Field(ge=0)
    qc: int = Field(ge=0)
    total: int = Field(ge=0)


class ErrorInfo(StrictModel):
    """Machine-readable failure category and a message safe for logs."""

    code: str
    message: str


class RenderResult(StrictModel):
    """Result document written next to a render job."""

    schema_version: Literal[1] = 1
    status: Literal["completed", "failed"]
    engine_version: str
    ffmpeg_version: str | None = None
    seed: int | None = None
    input_sha256: str | None = None
    output_sha256: str | None = None
    duration_before: float | None = None
    duration_after: float | None = None
    expected_duration: float | None = None
    segments: tuple[Segment, ...] = ()
    filter_complex: str | None = None
    params: SegmentSpeedParams | None = None
    qc: QcReport | None = None
    timings_ms: TimingsMs
    error: ErrorInfo | None = None

    @model_validator(mode="after")
    def _check_status_payload(self) -> Self:
        """Keep completed results complete and failed results explainable."""
        if self.status == "failed" and self.error is None:
            raise ValueError("failed result requires error")
        if self.status == "completed":
            required = (
                self.ffmpeg_version,
                self.input_sha256,
                self.output_sha256,
                self.duration_before,
                self.duration_after,
                self.filter_complex,
                self.params,
                self.qc,
            )
            if any(value is None for value in required):
                raise ValueError("completed result requires all render fields")
            if self.error is not None:
                raise ValueError("completed result cannot carry an error")
        return self
