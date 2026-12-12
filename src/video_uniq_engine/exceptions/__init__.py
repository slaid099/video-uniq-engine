"""Engine failures carrying a stable machine-readable code."""

from __future__ import annotations

__all__ = ["EngineError"]


class EngineError(Exception):
    """A user-facing engine failure with a stable code and safe message."""

    def __init__(self, code: str, message: str) -> None:
        """Store the failure code and the message reported to the caller."""
        super().__init__(message)
        self.code = code
        self.message = message
