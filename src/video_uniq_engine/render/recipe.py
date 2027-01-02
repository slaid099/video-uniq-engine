"""Canonical recipe serialization and deterministic profile version hashing."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence

from video_uniq_engine.render.resolution_class import (
    RESOLUTION_CLASS_VERSION,
    map_profile_resolution_class,
)
from video_uniq_engine.schemas.job.models import ProfileEffect

__all__ = ["canonical_recipe", "recipe_version"]


def canonical_recipe(
    effects: Sequence[ProfileEffect],
    profile_id: str | None = None,
) -> str:
    """Serialize a recipe into its canonical, order-preserving JSON form.

    With a ``profile_id`` the payload also pins the versioned resolution class,
    so a mapping change necessarily changes the recipe version. Without one the
    legacy effects-only form is kept for frozen reports and family validation.
    """
    payload: list[dict[str, object]] | dict[str, object] = [
        {"name": effect.name, "params": effect.params} for effect in effects
    ]
    if profile_id is not None:
        resolution_class = map_profile_resolution_class(profile_id)
        payload = {
            "effects": payload,
            "resolution_class": resolution_class.id,
            "resolution_class_version": RESOLUTION_CLASS_VERSION,
        }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def recipe_version(
    effects: Sequence[ProfileEffect],
    profile_id: str | None = None,
) -> str:
    """Return the SHA-256 of the canonical recipe, class included by id."""
    return hashlib.sha256(canonical_recipe(effects, profile_id).encode("utf-8")).hexdigest()
