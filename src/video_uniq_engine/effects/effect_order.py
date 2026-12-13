"""Donor phase order for profile effects before stage planning.

Registry groups merge effects that share a donor RNG stream. The donor also
randomizes its shufflable phase with ``seed + 50``; ``frame_ghosting`` belongs
to that phase and runs before the merged temporal stage. Other effects keep
their positions so a profile without ghosting is unaffected.
"""

from __future__ import annotations

from video_uniq_engine.effects.registry import EFFECT_REGISTRY
from video_uniq_engine.effects.temporal import FRAME_GHOSTING_NAME, TIMELINE_GROUP
from video_uniq_engine.effects.temporal_draws import shufflable_order
from video_uniq_engine.schemas.job.models import ProfileEffect

__all__ = ["effect_groups"]

_SHUFFLABLE_GROUPS = frozenset({"color", "texture", "frequency"})


def effect_groups(
    effects: tuple[ProfileEffect, ...],
    seed: int,
) -> list[list[ProfileEffect]]:
    """Collect registry groups and replay the donor shufflable phase order."""
    return _donor_shufflable_order(_registry_groups(effects), seed)


def _registry_groups(effects: tuple[ProfileEffect, ...]) -> list[list[ProfileEffect]]:
    """Collect every registry group into one stage at its first profile position.

    Effects in one group share a donor RNG stream and one filter stage, so
    splitting them would replay the stream and change every later draw.
    Ungrouped effects keep their profile order around those stages.
    """
    groups: list[list[ProfileEffect]] = []
    pending: dict[str, list[ProfileEffect]] = {}
    for effect in effects:
        definition = EFFECT_REGISTRY.get(effect.name)
        group = definition.group if definition is not None else None
        if group is not None and group in pending:
            pending[group].append(effect)
            continue
        groups.append([effect])
        if group is not None:
            pending[group] = groups[-1]
    return groups


def _donor_shufflable_order(
    groups: list[list[ProfileEffect]],
    seed: int,
) -> list[list[ProfileEffect]]:
    """Sort present shufflable groups by ``seed + 50`` and keep temporal after."""
    shufflable = [
        (index, group)
        for index, group in enumerate(groups)
        if _shufflable_category(group) is not None
    ]
    if not any(_shufflable_category(group) == FRAME_GHOSTING_NAME for _, group in shufflable):
        return groups

    rank = {name: index for index, name in enumerate(shufflable_order(seed))}
    ordered = sorted(
        shufflable,
        key=lambda item: _rank(_shufflable_category(item[1]), rank),
    )
    result = list(groups)
    for (index, _), (_, group) in zip(shufflable, ordered, strict=True):
        result[index] = group
    if not any(_is_timeline(group) for group in result):
        return result
    timeline_index = next(index for index, group in enumerate(result) if _is_timeline(group))
    timeline = result.pop(timeline_index)
    last_shufflable = max(
        index for index, group in enumerate(result) if _shufflable_category(group) is not None
    )
    result.insert(last_shufflable + 1, timeline)
    return result


def _rank(category: str | None, rank: dict[str, int]) -> int:
    """Return the donor rank of one shufflable category, last when unknown."""
    return len(rank) if category is None else rank.get(category, len(rank))


def _shufflable_category(group: list[ProfileEffect]) -> str | None:
    """Return the donor shufflable category of one merged profile group."""
    name = group[0].name
    if name in (FRAME_GHOSTING_NAME, "pixel_perturb"):
        return name
    definition = EFFECT_REGISTRY.get(name)
    if definition is not None and definition.group in _SHUFFLABLE_GROUPS:
        return definition.group
    return None


def _is_timeline(group: list[ProfileEffect]) -> bool:
    """Return whether one merged group is the shared timeline stage."""
    definition = EFFECT_REGISTRY.get(group[0].name)
    return definition is not None and definition.group == TIMELINE_GROUP
