"""Engine failures carrying a stable machine-readable code and retryability."""

from __future__ import annotations

__all__ = [
    "ERROR_STEPS",
    "NON_RETRYABLE_CODES",
    "RETRYABLE_CODES",
    "EngineError",
    "is_retryable",
]

NON_RETRYABLE_CODES = frozenset({"profile_not_calibrated"})

RETRYABLE_CODES = frozenset(
    {
        "effect_failed",
        "ffmpeg_timeout",
        "ffmpeg_failed",
        "qc_failed",
        "read_failed",
        "result_write_failed",
        "temp_create_failed",
        "output_write_failed",
    }
)

ERROR_STEPS = frozenset(
    {
        "validate",
        "probe",
        "plan",
        "render",
        "qc",
        "publish",
        "result",
        "internal",
    }
)


class EngineError(Exception):
    """A user-facing engine failure with a stable code, step and safe message."""

    def __init__(self, code: str, message: str, step: str = "internal") -> None:
        """Store the failure code, message and failing pipeline step."""
        if step not in ERROR_STEPS:
            raise ValueError(f"unknown engine error step: {step}")
        super().__init__(message)
        self.code = code
        self.message = message
        self.step = step


def is_retryable(code: str) -> bool:
    """Return whether a failure code describes a transient render failure."""
    return code in RETRYABLE_CODES and code not in NON_RETRYABLE_CODES
