"""Skip policy for the integrity-only effect sweep.

A skip is only acceptable when the fixture itself makes an integrity check
inapplicable. A technical measurement failure on a standard fixture must never
switch a mandatory integrity check off for the whole sweep.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from tests.fixtures.effect_matrix import SweepCase

__all__ = [
    "REQUIRED_CHECKS",
    "allowed_skips",
    "allowed_warnings",
    "disallowed_skips",
]

REQUIRED_CHECKS = frozenset(
    {
        "audio_level",
        "black_frames",
        "crop",
        "duration",
        "flicker",
        "frame_rate",
        "frame_size",
        "freeze",
        "uniform_frames",
        "video_decode",
    }
)

# Effects that deliberately change the output timeline and may have sampled
# frames outside the mapped source range.
_TIMELINE_EFFECTS = frozenset(
    {
        "frame_blend",
        "frame_ghosting",
        "frame_repeat",
        "micro_cuts",
        "segment_speed",
        "speed",
        "time_trim",
    }
)
_FIXTURE_SKIPS: dict[str, frozenset[str]] = {
    # A uniformly green source has no motion for freeze detection.
    "vertical_green_source": frozenset({"static_source"}),
}


def allowed_skips(case: SweepCase) -> frozenset[str]:
    """Return skip reasons the fixture can legitimately produce."""
    return _FIXTURE_SKIPS.get(case.fixture, frozenset())


def allowed_warnings(case: SweepCase) -> Mapping[str, frozenset[str]]:
    """Return warn reasons the case can legitimately produce.

    A retimed timeline may have sampled output frames outside the reliable
    source frame range, so the solid-color comparison may warn with
    ``source_frame_unmapped``.
    """
    if case.effect in _TIMELINE_EFFECTS:
        return {"uniform_frames": frozenset({"source_frame_unmapped"})}
    return {}


def disallowed_skips(
    record: Mapping[str, Any],
    case: SweepCase,
) -> list[str]:
    """Return skip reasons that the case does not justify."""
    reason = str(record.get("reason") or "")
    allowed = allowed_skips(case)
    return [item for item in reason.split(",") if item and item not in allowed]
