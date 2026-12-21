"""Deterministic overlay asset selection for manifest and directory pools."""

from __future__ import annotations

import random
from collections.abc import Callable
from random import Random

from video_uniq_engine.effects.config import OVERLAY_EXTENSIONS, AssetChoice
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.compositing_params import OverlayParams
from video_uniq_engine.schemas.effect.models import EffectContext

__all__ = ["choose_overlay", "overlay_rng"]


def overlay_rng(context: EffectContext) -> Random:
    """Return the overlay RNG, salted by profile in manifest mode."""
    if context.overlay_pool is not None:
        return random.Random(f"overlay:{context.seed}:{context.profile_id or ''}")
    return effect_rng(context.seed, "overlay")


def choose_overlay(
    context: EffectContext,
    params: OverlayParams,
    rng: Random,
    directory_choice: Callable[..., AssetChoice],
) -> AssetChoice:
    """Choose from the sorted manifest pool or the legacy asset directory."""
    pool = context.overlay_pool
    if pool is None:
        return directory_choice(params.overlay_dir, rng=rng, extensions=OVERLAY_EXTENSIONS)
    asset = pool.assets[rng.randrange(len(pool.assets))]
    return AssetChoice(asset=asset, reason=None)
