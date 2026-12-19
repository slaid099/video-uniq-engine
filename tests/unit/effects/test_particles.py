"""Unit tests for the standalone particle field."""

from __future__ import annotations

from pathlib import Path

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.effects.particles import plan_particles
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.schemas.effect.params import ParticlesParams
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry


def _context(
    *,
    width: int = 320,
    height: int = 240,
    seed: int = 17,
    canonical: bool = True,
    geometry: Geometry | None = None,
) -> EffectContext:
    """Build an effect context for a synthetic source."""
    source = MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=4.0,
        width=width,
        height=height,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=4.0,
        audio_duration=4.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        pix_fmt="yuv420p",
        color_range="tv",
        colorspace="bt709",
    )
    return EffectContext(
        source=source,
        input_duration=4.0,
        seed=seed,
        strip_fps=True,
        has_audio=True,
        geometry=geometry,
        canonical=canonical,
    )


def test_particles_are_default_off() -> None:
    """The donor default records an explicit disabled no-op."""
    plan = plan_particles(_context(), ParticlesParams())

    assert plan.filter_complex is None
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "disabled_by_default"
    assert entry.params["particles_enabled"] is False


def test_enabled_particles_build_one_overlay_per_donor_particle() -> None:
    """Density is divided by three and every particle gets a moving overlay."""
    plan = plan_particles(
        _context(),
        ParticlesParams(
            particles_enabled=True,
            particles_density_min=120,
            particles_density_max=120,
            particles_size_min=3,
            particles_size_max=3,
            particles_opacity_min=0.5,
            particles_opacity_max=0.5,
            particles_speed_min=0.2,
            particles_speed_max=0.2,
        ),
    )

    assert plan.filter_complex is not None
    assert plan.filter_complex.count("overlay=") == 40
    assert plan.filter_complex.count("color=c=") == 40
    assert "t*" in plan.filter_complex
    assert "eval=frame" in plan.filter_complex
    assert "[vout]" in plan.filter_complex
    entry = plan.applied_effects[0]
    assert entry.applied is True
    assert entry.params["count"] == 40
    assert entry.params["density"] == 120
    assert len(entry.params["specs"]) == 40
    assert all(2 <= spec["size"] <= 4 for spec in entry.params["specs"])
    assert all(0.1 <= spec["opacity"] <= 1.0 for spec in entry.params["specs"])


def test_particles_use_the_stage_geometry_for_draw_ranges() -> None:
    """A later geometry stage supplies the actual frame size for the field."""
    plan = plan_particles(
        _context(geometry=Geometry(width=100, height=50)),
        ParticlesParams(particles_enabled=True, particles_density_min=9, particles_density_max=9),
    )

    entry = plan.applied_effects[0]
    assert entry.applied is True
    assert plan.geometry == Geometry(width=100, height=50)
    specs = entry.params["specs"]
    assert all(0 <= spec["x0"] <= 100 for spec in specs)
    assert all(0 <= spec["y0"] <= 50 for spec in specs)


def test_particles_are_deterministic_and_seed_sensitive() -> None:
    """One seed replays every coordinate, phase and colour."""
    params = ParticlesParams(
        particles_enabled=True, particles_density_min=30, particles_density_max=30
    )
    first = plan_particles(_context(seed=5), params)
    second = plan_particles(_context(seed=5), params)
    other = plan_particles(_context(seed=6), params)

    assert first.filter_complex == second.filter_complex
    assert first.applied_effects[0].params == second.applied_effects[0].params
    assert first.filter_complex != other.filter_complex


def test_particles_declare_expected_flicker_allowance() -> None:
    """Dense moving particles legitimately change luma every frame."""
    expectation = EFFECT_REGISTRY["particles"].qc_expectations

    assert expectation is not None
    assert expectation.flicker is True


def test_particles_keep_the_stage_contract() -> None:
    """The particle stage never changes geometry, duration or audio."""
    plan = plan_particles(_context(), ParticlesParams(particles_enabled=True))

    assert plan.segments is None
    assert plan.expected_duration == 4.0
    assert plan.qc_profile.expected_geometry == Geometry(width=320, height=240)
    assert plan.qc_profile.audio == "preserve"
    assert plan.qc_profile.output_color is not None
