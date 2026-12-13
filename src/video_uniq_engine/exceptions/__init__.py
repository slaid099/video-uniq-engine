"""Engine failures carrying a stable machine-readable code and retryability."""

from __future__ import annotations

__all__ = ["RETRYABLE_CODES", "EngineError", "is_retryable"]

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


class EngineError(Exception):
    """A user-facing engine failure with a stable code and safe message."""

    def __init__(self, code: str, message: str) -> None:
        """Store the failure code and the message reported to the caller."""
        super().__init__(message)
        self.code = code
        self.message = message


def is_retryable(code: str) -> bool:
    """Return whether a failure code describes a transient render failure."""
    return code in RETRYABLE_CODES
