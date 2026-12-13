"""Validation shared by merged effect groups."""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import BaseModel

from video_uniq_engine.exceptions import EngineError

__all__ = ["reject_unknown_effects"]


def reject_unknown_effects(
    effects: Mapping[str, BaseModel],
    count: int,
    known: Mapping[str, object],
    kind: str,
) -> None:
    """Reject duplicate and unknown names before any shared RNG draw."""
    if len(effects) != count:
        raise EngineError("invalid_job", f"{kind} group contains duplicate effects")
    unknown = sorted(name for name in effects if name not in known)
    if unknown:
        raise EngineError("unknown_effect", f"unknown {kind} effect: {unknown[0]}")
