"""Skip policy for the objective effect sweep.

A skip is only acceptable when the case itself makes the check inapplicable or
when the optional VMAF tool is missing. A technical measurement failure on a
standard fixture must never switch a mandatory metric off for the whole sweep.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from tests.fixtures.effect_matrix import SweepCase
from video_uniq_engine.effects import EFFECT_REGISTRY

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
        "face_preservation",
        "flicker",
        "frame_rate",
        "frame_size",
        "freeze",
        "psnr",
        "ssim",
        "uniform_frames",
        "video_decode",
        "vmaf",
    }
)

# Effects that deliberately change the output timeline and therefore need a map.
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
_TIMELINE_SKIPS = frozenset({"time_map_required", "duration_mismatch"})
_VMAF_SKIPS = frozenset({"vmaf_unavailable", "vmaf_model_unavailable"})
# Only effects whose declared transform makes VMAF meaningless may skip it
# with the explicit applicability reason.
_VMAF_INAPPLICABLE_EFFECTS = frozenset(
    name for name, definition in EFFECT_REGISTRY.items() if not definition.vmaf_applicable
)
# Synthetic sweep fixtures contain no human face, so the face guard must skip
# explicitly instead of passing or failing on detector noise.
_FACE_SKIPS = frozenset({"no_faces"})
_FIXTURE_SKIPS: dict[str, frozenset[str]] = {
    # A uniformly green source has no motion for freeze detection.
    "vertical_green_source": frozenset({"static_source"}),
}


def allowed_skips(case: SweepCase, *, vmaf_ready: bool) -> frozenset[str]:
    """Return skip reasons the case can legitimately produce."""
    allowed = set(_FACE_SKIPS)
    if not vmaf_ready:
        allowed.update(_VMAF_SKIPS)
    if case.effect in _VMAF_INAPPLICABLE_EFFECTS:
        allowed.add("vmaf_not_applicable")
    if case.effect in _TIMELINE_EFFECTS:
        allowed.update(_TIMELINE_SKIPS)
    allowed.update(_FIXTURE_SKIPS.get(case.fixture, frozenset()))
    return frozenset(allowed)


def allowed_warnings(case: SweepCase) -> Mapping[str, frozenset[str]]:
    """Return warn reasons the case can legitimately produce.

    A retimed timeline has no exact map back to the sampled source frames, so
    the solid-color comparison may only warn with ``time_map_required``.
    """
    if case.effect in _TIMELINE_EFFECTS:
        return {"uniform_frames": frozenset({"time_map_required"})}
    return {}


def disallowed_skips(
    record: Mapping[str, Any],
    case: SweepCase,
    *,
    vmaf_ready: bool,
) -> list[str]:
    """Return skip reasons that the case does not justify."""
    reason = str(record.get("reason") or "")
    allowed = allowed_skips(case, vmaf_ready=vmaf_ready)
    return [item for item in reason.split(",") if item and item not in allowed]
