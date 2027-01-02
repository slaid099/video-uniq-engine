"""Deterministic channel profiles assembled from fixed pipeline slots.

A channel profile chooses at most one approved family per fixed slot by hashing
``channel_id`` with SHA-256. The implicit ``nothing`` option lets a slot stay
empty, so no category rules or automatic cross-slot combinations exist.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profile_families import validate_external_profile_id
from video_uniq_engine.render.profile_family_data import FAMILIES
from video_uniq_engine.schemas.job.models import ProfileEffect

if TYPE_CHECKING:
    from video_uniq_engine.render.profiles import Profile

__all__ = ["CHANNEL_SLOTS", "SLOT_OPTIONS", "assemble_channel_profile"]

_PREPASS_EFFECTS = frozenset({"dct_perturb"})
_SEGMENT_MAP_EFFECTS = frozenset({"segment_speed"})

CHANNEL_SLOTS: tuple[str, ...] = (
    "color",
    "grain",
    "microgeometry",
    "overlay",
    "audio",
    "segment_speed",
    "speed",
    "frame_repeat",
    "encoding",
)

SLOT_OPTIONS: dict[str, tuple[str, ...]] = {
    "color": ("family/color", "family/color-grade"),
    "grain": ("family/grain",),
    "microgeometry": (
        "family/microgeometry",
        "family/rotate",
        "family/rotation-wobble",
        "family/cascade-all-no-edge",
    ),
    "overlay": ("family/overlay-max", "family/pip-composite"),
    "audio": (
        "family/audio",
        "family/audio-rate",
        "family/audio-midrange-echo",
        "family/audio-modulation",
        "family/audio-quiet-bed",
        "family/audio-chorus",
        "family/audio-flanger",
        "family/audio-compression",
        "family/audio-modulation-quiet-bed",
        "family/audio-eq-tilt",
        "family/audio-stereo-expand",
        "family/audio-room-reverb",
        "family/audio-chorus-flanger-compression-modulation-quiet-bed",
    ),
    "segment_speed": ("family/segment-speed",),
    "speed": ("family/speed",),
    "frame_repeat": ("family/frame-repeat",),
    "encoding": ("family/encoding",),
}


def assemble_channel_profile(channel_id: str) -> Profile:
    """Assemble the deterministic profile of one channel from fixed slots.

    Raises:
        EngineError: ``invalid_job`` for an invalid channel id or an invalid
            ``SLOT_OPTIONS`` table.
    """
    profile_id = _channel_profile_id(channel_id)
    slot_effects = _validated_slot_effects()
    selected: list[ProfileEffect] = []
    for slot in CHANNEL_SLOTS:
        options: list[tuple[ProfileEffect, ...] | None] = [None, *slot_effects[slot]]
        index = _channel_hash(f"{channel_id}:{slot}") % len(options)
        chosen = options[index]
        if chosen is not None:
            selected.extend(_dedupe_effects(selected, chosen))
    if not selected:
        selected.extend(_fallback_effects(slot_effects))
    selected = _planning_order(selected)
    from video_uniq_engine.render.profiles import attach_resolution_class, build_profile

    return attach_resolution_class(build_profile(profile_id, tuple(selected)))


def _channel_profile_id(channel_id: str) -> str:
    """Validate a channel id and return its internal profile id."""
    if not isinstance(channel_id, str) or not channel_id:
        raise EngineError("invalid_job", "channel id must be non-empty", "validate")
    if "/" in channel_id:
        raise EngineError(
            "invalid_job",
            f"invalid channel id {channel_id!r}: must not contain '/'",
            "validate",
        )
    profile_id = f"channel/{channel_id}"
    try:
        validate_external_profile_id(profile_id)
    except EngineError as exc:
        raise EngineError(
            "invalid_job",
            f"invalid channel id {channel_id!r}: {exc.message}",
            "validate",
        ) from exc
    return profile_id


def _validated_slot_effects() -> dict[str, tuple[tuple[ProfileEffect, ...], ...]]:
    """Validate the fixed slot table against approved FAMILIES."""
    from video_uniq_engine.render.profiles import build_profile

    missing_slots = [slot for slot in CHANNEL_SLOTS if slot not in SLOT_OPTIONS]
    unknown_slots = sorted(set(SLOT_OPTIONS) - set(CHANNEL_SLOTS))
    if missing_slots or unknown_slots:
        details = ", ".join((*missing_slots, *unknown_slots))
        raise EngineError(
            "invalid_job",
            f"SLOT_OPTIONS does not match CHANNEL_SLOTS: {details}",
            "validate",
        )
    approved = {family.id: family for family in FAMILIES if family.status == "approved"}
    resolved: dict[str, tuple[tuple[ProfileEffect, ...], ...]] = {}
    for slot in CHANNEL_SLOTS:
        option_ids = tuple(SLOT_OPTIONS.get(slot, ()))
        if len(set(option_ids)) != len(option_ids):
            raise EngineError(
                "invalid_job",
                f"slot {slot} declares duplicate options",
                "validate",
            )
        effects: list[tuple[ProfileEffect, ...]] = []
        for option_id in option_ids:
            family = approved.get(option_id)
            if family is None:
                raise EngineError(
                    "invalid_job",
                    f"slot {slot} references unapproved profile family: {option_id}",
                    "validate",
                )
            effects.append(build_profile(family.id, family.effects).effects)
        resolved[slot] = tuple(effects)
    return resolved


def _dedupe_effects(
    selected: list[ProfileEffect],
    incoming: tuple[ProfileEffect, ...],
) -> list[ProfileEffect]:
    """Return incoming effects whose names are not already selected.

    The fixed slots were disjoint before v0.5.0. The approved video cascade
    shares ``pip_composite`` with the overlay slot, so the earlier slot wins
    and the later duplicate is dropped instead of failing the whole profile.
    """
    names = {effect.name for effect in selected}
    return [effect for effect in incoming if effect.name not in names]


def _planning_order(effects: list[ProfileEffect]) -> list[ProfileEffect]:
    """Return effects in a valid order for ``plan_profile``.

    The fixed slot order puts ``microgeometry`` before ``segment_speed``, but
    the approved video cascade contains a pre-pass and a duration-changing
    stage. A pre-pass must be first, and a segment map must precede every
    duration-changing effect, so both groups move ahead of the other effects
    while keeping their relative order.
    """
    prepass = [effect for effect in effects if effect.name in _PREPASS_EFFECTS]
    segments = [effect for effect in effects if effect.name in _SEGMENT_MAP_EFFECTS]
    rest = [
        effect
        for effect in effects
        if effect.name not in _PREPASS_EFFECTS and effect.name not in _SEGMENT_MAP_EFFECTS
    ]
    return [*prepass, *segments, *rest]


def _fallback_effects(
    slot_effects: dict[str, tuple[tuple[ProfileEffect, ...], ...]],
) -> tuple[ProfileEffect, ...]:
    """Return the first option of the first non-empty slot for an all-empty draw."""
    for slot in CHANNEL_SLOTS:
        if slot_effects[slot]:
            return slot_effects[slot][0]
    raise EngineError("invalid_job", "no approved channel profile options", "validate")


def _channel_hash(value: str) -> int:
    """Return the first 8 SHA-256 bytes as a big-endian integer."""
    digest = hashlib.sha256(value.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")
