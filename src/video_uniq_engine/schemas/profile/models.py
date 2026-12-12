"""Engine-owned profile data model."""

from __future__ import annotations

from dataclasses import dataclass

from video_uniq_engine.schemas.job.models import ProfileEffect

__all__ = ["Profile"]


@dataclass(frozen=True)
class Profile:
    """Engine-owned recipe: id, deterministic version and ordered effects."""

    id: str
    recipe_version: str
    effects: tuple[ProfileEffect, ...]
