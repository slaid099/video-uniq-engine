"""Typed data of the timeline effect wave.

``TimelineDraw`` is one donor-order draw of the shared ``seed + 200`` stream.
``TrimDecision`` is the resolved input interval of one ``time_trim`` plan.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["TimelineDraw", "TrimDecision"]


@dataclass(frozen=True)
class TimelineDraw:
    """One donor-order draw of the shared timeline random stream."""

    speed: float
    blend_probability: float
    blend_roll: float
    blend_opacity: float | None
    repeat_probability: float
    repeat_roll: float
    num_frames: int | None
    repetitions: tuple[int, ...]


@dataclass(frozen=True)
class TrimDecision:
    """Resolved input interval of one time-trim plan."""

    start: float
    end: float
    duration: float
    applied: bool
    reason: str | None = None

    @property
    def output_duration(self) -> float:
        """Return the remaining input duration, never negative."""
        return max(0.0, self.duration - self.start - self.end)
