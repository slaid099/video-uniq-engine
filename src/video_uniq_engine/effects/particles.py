"""Standalone particles effect: deterministic moving drawboxes.

Particles are deliberately independent from the external overlay/PiP asset
wave. Every coordinate, speed, phase, colour and opacity is drawn from the
donor ``seed + 600`` namespace, and positions use the drawbox ``in_w``/``in_h``
runtime variables so a later geometry stage cannot clip them against a stale
probe size.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass
from typing import Any

from video_uniq_engine.effects.filter_graph import (
    compose_pixel_graph,
    pixel_plan,
    pixel_prefix,
    quote_value,
)
from video_uniq_engine.effects.params import effect_rng, effect_seed
from video_uniq_engine.effects.plan import EffectContext, input_geometry
from video_uniq_engine.schemas.effect.models import EffectPlan
from video_uniq_engine.schemas.effect.params import ParticlesParams
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = [
    "DISABLED_BY_DEFAULT",
    "PARTICLES_NAME",
    "ParticleSpec",
    "plan_particles",
]

PARTICLES_NAME = "particles"
DISABLED_BY_DEFAULT = "disabled_by_default"
_PARTICLE_COLORS = (
    "0xFFD700",
    "0xFFFFFF",
    "0xC0C0C0",
    "0xFFC0CB",
    "0xADD8E6",
    "0xFF6347",
    "0x40E0D0",
    "0xFFA500",
    "0xDA70D6",
    "0x00CED1",
    "0xFF1493",
    "0x7B68EE",
    "0x32CD32",
    "0xFF4500",
    "0x9370DB",
    "0x00BFFF",
    "0xFF69B4",
    "0xFFDAB9",
    "0x90EE90",
    "0xDDA0DD",
)


@dataclass(frozen=True)
class ParticleSpec:
    """Deterministic parameters of one drawbox particle."""

    x0: int
    y0: int
    amp_x: int
    amp_y: int
    freq_x: float
    freq_y: float
    phase_x: float
    phase_y: float
    size: int
    opacity: float
    color: str


@dataclass(frozen=True)
class _ParticleParams:
    """Shared generation parameters of one particle field."""

    count: int
    width: int
    height: int
    size: int
    opacity: float
    speed: float
    color: str


def plan_particles(context: EffectContext, params: ParticlesParams) -> EffectPlan:
    """Plan the default-off particle field and its drawbox chain."""
    geometry = input_geometry(context)
    prefix = pixel_prefix(context)
    if not params.particles_enabled:
        graph = compose_pixel_graph(prefix, [])
        entry = AppliedEffect(
            name=PARTICLES_NAME,
            params=params.model_dump(mode="json"),
            applied=False,
            reason=DISABLED_BY_DEFAULT,
        )
        return pixel_plan(context, graph, (entry,))
    rng = effect_rng(context.seed, PARTICLES_NAME)
    opacity = rng.uniform(params.particles_opacity_min, params.particles_opacity_max)
    density = rng.randint(params.particles_density_min, params.particles_density_max)
    count = max(1, density // 3)
    size = rng.randint(params.particles_size_min, params.particles_size_max)
    speed = rng.uniform(params.particles_speed_min, params.particles_speed_max)
    color = rng.choice(_PARTICLE_COLORS)
    field = _ParticleParams(
        count=count,
        width=geometry.width,
        height=geometry.height,
        size=size,
        opacity=opacity,
        speed=speed,
        color=color,
    )
    specs = _make_particles(field, effect_seed(context.seed, PARTICLES_NAME))
    filters = [_particle_filter(spec) for spec in specs]
    graph = compose_pixel_graph(prefix, filters)
    resolved: dict[str, Any] = {
        "count": count,
        "density": density,
        "size": size,
        "speed": round(speed, 6),
        "opacity": round(opacity, 6),
        "color": color,
        "specs": [asdict(spec) for spec in specs],
    }
    entry = AppliedEffect(
        name=PARTICLES_NAME,
        params={**params.model_dump(mode="json"), **resolved},
        applied=True,
    )
    return pixel_plan(context, graph, (entry,))


def _make_particles(params: _ParticleParams, seed: int) -> list[ParticleSpec]:
    """Generate the donor particle field from one seed."""
    rng = random.Random(seed)
    specs: list[ParticleSpec] = []
    for _ in range(params.count):
        specs.append(
            ParticleSpec(
                x0=rng.randint(0, params.width),
                y0=rng.randint(0, params.height),
                amp_x=int(params.speed * params.width * rng.uniform(0.3, 1.0)),
                amp_y=int(params.speed * params.height * rng.uniform(0.3, 1.0)),
                freq_x=rng.uniform(0.5, 2.5),
                freq_y=rng.uniform(0.5, 2.5),
                phase_x=rng.uniform(0, 6.283),
                phase_y=rng.uniform(0, 6.283),
                size=rng.randint(max(1, params.size - 1), params.size + 1),
                opacity=max(0.1, min(1.0, params.opacity + rng.uniform(-0.15, 0.15))),
                color=params.color,
            )
        )
    return specs


def _particle_filter(spec: ParticleSpec) -> str:
    """Build one drawbox filter with runtime frame-size modulo coordinates."""
    x_expr = f"mod({spec.x0}+{spec.amp_x}*sin(t*{spec.freq_x:.3f}+{spec.phase_x:.3f}),in_w)"
    y_expr = f"mod({spec.y0}+{spec.amp_y}*cos(t*{spec.freq_y:.3f}+{spec.phase_y:.3f}),in_h)"
    return (
        f"drawbox=x={quote_value(x_expr)}:y={quote_value(y_expr)}:"
        f"w={spec.size}:h={spec.size}:color={spec.color}@{spec.opacity:.2f}:t=fill"
    )
