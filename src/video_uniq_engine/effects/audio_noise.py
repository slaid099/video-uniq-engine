"""Explicitly seeded white-noise graph fragment for ``audio_noise``.

The donor used ``aeval`` with ``random(0)``, whose stream cannot be seeded and
therefore breaks replay. The engine mixes a seeded ``anoisesrc`` source instead.
The mix never renormalizes the original track and ends with a limiter, so the
noise stays inside a safe PCM range before AAC encoding.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["NoisePlan", "noise_graph_fragment", "noise_source_filter"]


@dataclass(frozen=True)
class NoisePlan:
    """Resolved parameters of one seeded noise mix."""

    level: float
    seed: int
    sample_rate: int
    channel_layout: str
    duration: float
    color: str = "white"


def noise_source_filter(plan: NoisePlan) -> str:
    """Return the seeded noise source and the resample to the input layout."""
    return (
        f"anoisesrc=color={plan.color}:amplitude={plan.level:.6f}"
        f":duration={plan.duration:.6f}:sample_rate={plan.sample_rate}"
        f":seed={plan.seed},aresample=osr={plan.sample_rate}:ochl={plan.channel_layout}"
    )


def noise_graph_fragment(base_label: str, out_label: str, plan: NoisePlan) -> str:
    """Mix one noise source with the current audio and force stereo output.

    ``duration=first`` keeps the original track as the timeline owner and
    ``normalize=0`` prevents ``amix`` from attenuating it. The limiter is the
    safety net for the additive mix, and ``aformat`` gives the donor stereo
    branch an explicit named layout.
    """
    source = noise_source_filter(plan)
    return (
        f"{source}[an_src];"
        f"[{base_label}][an_src]amix=inputs=2:weights='1 1':duration=first:"
        f"dropout_transition=0:normalize=0,alimiter=limit=0.95,"
        f"aformat=channel_layouts=stereo[{out_label}]"
    )
