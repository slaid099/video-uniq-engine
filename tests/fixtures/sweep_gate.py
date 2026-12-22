"""Skip policy for the objective effect sweep.

A skip is only acceptable when the fixture itself makes the check
inapplicable. A technical measurement failure on a standard fixture must never
switch a mandatory integrity metric off for the whole sweep.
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

_FIXTURE_SKIPS: dict[str, frozenset[str]] = {
    # A uniformly green source has no motion for freeze detection.
    "vertical_green_source": frozenset({"static_source"}),
}


def allowed_skips(case: SweepCase) -> frozenset[str]:
    """Return skip reasons the fixture can legitimately produce."""
    return _FIXTURE_SKIPS.get(case.fixture, frozenset())


def allowed_warnings(case: SweepCase) -> Mapping[str, frozenset[str]]:
    """Return warn reasons the case can legitimately produce."""
    del case
    return {}


def disallowed_skips(
    record: Mapping[str, Any],
    case: SweepCase,
) -> list[str]:
    """Return skip reasons that the case does not justify."""
    reason = str(record.get("reason") or "")
    allowed = allowed_skips(case)
    return [item for item in reason.split(",") if item and item not in allowed]
