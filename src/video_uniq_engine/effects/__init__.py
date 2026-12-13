"""Explicit effect registry; no dynamic plugin imports."""

from __future__ import annotations

from video_uniq_engine.effects.catalog import (
    EFFECT_REGISTRY,
    EffectDefinition,
    compose_filter,
    merge_qc_profiles,
    plan_effect,
    plan_effect_group,
)
from video_uniq_engine.effects.plan import EffectContext, EffectPlan, EffectPlanner

__all__ = [
    "EFFECT_REGISTRY",
    "EffectContext",
    "EffectDefinition",
    "EffectPlan",
    "EffectPlanner",
    "compose_filter",
    "merge_qc_profiles",
    "plan_effect",
    "plan_effect_group",
]
