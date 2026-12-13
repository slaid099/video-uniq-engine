"""Standalone particles effect: deterministic moving overlays.

Particles are deliberately independent from the external overlay/PiP asset
wave. Every coordinate, speed, phase, colour and opacity is drawn from the
donor ``seed + 600`` namespace. Each particle is a small colour source overlaid
with a time-aware ``t`` expression, so positions actually animate frame by
frame without depending on a stale probe size.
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
class _ParticleSpec:
    """Deterministic motion parameters of one overlaid particle."""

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
    """Plan the default-off particle field and its moving overlay chain."""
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
    graph = _particle_graph(context, specs)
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


def _make_particles(params: _ParticleParams, seed: int) -> list[_ParticleSpec]:
    """Generate the donor particle field from one seed."""
    rng = random.Random(seed)
    specs: list[_ParticleSpec] = []
    for _ in range(params.count):
        specs.append(
            _ParticleSpec(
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


def _particle_graph(context: EffectContext, specs: list[_ParticleSpec]) -> str:
    """Build one overlay chain of time-aware moving colour boxes."""
    base = compose_pixel_graph(pixel_prefix(context), [])
    base = "[vin]format=yuv420p[pfield0]" if base is None else base.replace("[vout]", "[pfield0]")
    parts = [base]
    for index, spec in enumerate(specs):
        parts.append(
            f"color=c={spec.color}@{spec.opacity:.2f}:s={spec.size}x{spec.size}:"
            f"r={context.source.fps:.6f}:d={context.input_duration:.6f},format=rgba"
            f"[pbox{index}]"
        )
        parts.append(_overlay_filter(spec, index))
    parts.append(f"[pfield{len(specs)}]format=yuv420p[vout]")
    return ";".join(parts)


def _overlay_filter(spec: _ParticleSpec, index: int) -> str:
    """Build one overlay with timestamp-driven x/y expressions."""
    width = "max(1,main_w-overlay_w)"
    height = "max(1,main_h-overlay_h)"
    x_expr = f"mod({spec.x0}+{spec.amp_x}*sin(t*{spec.freq_x:.3f}+{spec.phase_x:.3f}),{width})"
    y_expr = f"mod({spec.y0}+{spec.amp_y}*cos(t*{spec.freq_y:.3f}+{spec.phase_y:.3f}),{height})"
    return (
        f"[pfield{index}][pbox{index}]overlay=x={quote_value(x_expr)}:"
        f"y={quote_value(y_expr)}:eval=frame:shortest=1[pfield{index + 1}]"
    )
