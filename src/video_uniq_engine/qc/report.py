"""Small constructors shared by the QC check groups."""

from __future__ import annotations

from video_uniq_engine.schemas.result.models import QcCheck

__all__ = ["check"]


def check(name: str, ok: bool, details: str) -> QcCheck:
    """Build a pass/fail check from a boolean condition."""
    return QcCheck(name=name, status="pass" if ok else "fail", details=details)
