"""Unit tests for the texture wave: noise layers, unsharp and pixel noise."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.effects.params import effect_rng, effect_seed, ffmpeg_seed
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.effects.texture import (
    plan_pixel_perturb,
    plan_texture_effect,
    plan_texture_group,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.params import (
    NoiseDustParams,
    NoiseGrainParams,
    NoiseMainParams,
    ParticlesParams,
    PixelPerturbParams,
    UnsharpParams,
)
from video_uniq_engine.schemas.media.models import MediaInfo


def _context(
    *,
    width: int = 320,
    height: int = 240,
    seed: int = 7,
    canonical: bool = True,
    tagged: bool = True,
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
        color_range="tv" if tagged else None,
        colorspace="bt709" if tagged else None,
    )
    return EffectContext(
        source=source,
        input_duration=4.0,
        seed=seed,
        strip_fps=True,
        has_audio=True,
        canonical=canonical,
    )


def test_noise_main_draws_the_donor_strength_and_ffmpeg_seed() -> None:
    """The first shared draw is the always-on temporal noise strength."""
    context = _context()
    expected_seed = ffmpeg_seed(effect_seed(context.seed, "texture"))

    plan = plan_texture_effect(
        context,
        NoiseMainParams(noise_main_min=11, noise_main_max=11),
    )

    assert plan.filter_complex == (
        f"[vin]noise=alls=11:allf=t:all_seed={expected_seed},format=yuv420p[vout]"
    )
    entry = plan.applied_effects[0]
    assert entry.applied is True
    assert entry.params["strength"] == 11
    assert entry.params["flags"] == "t"
    assert entry.params["seed"] == expected_seed


def test_noise_layers_keep_the_donor_draw_order_and_manifest_order() -> None:
    """Dust and grain follow the donor stream even when the profile reorders them."""
    context = _context()
    plan = plan_texture_group(
        context,
        (
            (
                "noise_grain",
                NoiseGrainParams(noise_grain_probability_min=1.0, noise_grain_probability_max=1.0),
            ),
            ("noise_main", NoiseMainParams(noise_main_min=9, noise_main_max=9)),
            (
                "noise_dust",
                NoiseDustParams(noise_dust_probability_min=0.0, noise_dust_probability_max=0.0),
            ),
        ),
    )

    graph = plan.filter_complex
    assert graph is not None
    assert graph.index("allf=t:") < graph.index("allf=a")
    assert "allf=t+u" not in graph
    assert [entry.name for entry in plan.applied_effects] == [
        "noise_grain",
        "noise_main",
        "noise_dust",
    ]
    dust = plan.applied_effects[2]
    assert dust.applied is False
    assert dust.reason == "probability_skip"


def test_noise_dust_and_grain_use_their_donor_flags() -> None:
    """The probability-gated layers map to uniform and averaged donor flags."""
    context = _context()
    plan = plan_texture_group(
        context,
        (
            (
                "noise_dust",
                NoiseDustParams(noise_dust_probability_min=1.0, noise_dust_probability_max=1.0),
            ),
            (
                "noise_grain",
                NoiseGrainParams(noise_grain_probability_min=1.0, noise_grain_probability_max=1.0),
            ),
        ),
    )

    assert plan.filter_complex is not None
    assert plan.filter_complex.count("allf=t+u") == 1
    assert plan.filter_complex.count("allf=a") == 1


def test_unsharp_near_zero_amount_is_an_explicit_noop() -> None:
    """The donor epsilon gate records a no-op instead of a neutral filter."""
    plan = plan_texture_effect(
        _context(),
        UnsharpParams(unsharp_min=0.0, unsharp_max=0.0),
    )

    assert plan.filter_complex is None
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "unsharp_no_op"
    assert entry.params["amount"] == 0.0


def test_unsharp_draws_a_donor_kernel_and_amount() -> None:
    """The active unsharp branch pins the amount and one odd kernel."""
    context = _context()
    rng = effect_rng(context.seed, "texture")
    rng.uniform(0.0, 0.0)
    kernel = rng.choice((3, 5, 7, 9))

    plan = plan_texture_effect(
        context,
        UnsharpParams(unsharp_min=1.0, unsharp_max=1.0),
    )

    assert plan.filter_complex is not None
    assert f"luma_msize_x={kernel}" in plan.filter_complex
    assert f"luma_msize_y={kernel}" in plan.filter_complex
    assert "luma_amount=1.000000" in plan.filter_complex
    entry = plan.applied_effects[0]
    assert entry.applied is True
    assert entry.params["kernel"] == kernel
    assert entry.params["amount"] == 1.0


def test_pixel_perturb_applies_a_seeded_geq_hash() -> None:
    """An active pixel perturbation quotes one deterministic luma expression."""
    context = _context()
    plan = plan_pixel_perturb(
        context,
        PixelPerturbParams(
            pixel_perturb_probability_min=1.0,
            pixel_perturb_probability_max=1.0,
            pixel_perturb_strength_min=4.0,
            pixel_perturb_strength_max=4.0,
        ),
    )

    assert plan.filter_complex is not None
    assert "geq=lum='clip(lum(X,Y)+(" in plan.filter_complex
    assert ":cb='cb(X,Y)':cr='cr(X,Y)'" in plan.filter_complex
    assert ")*0.001)*43758.5453,1))-0.5)*4.000000,0,255)'" in plan.filter_complex
    entry = plan.applied_effects[0]
    assert entry.applied is True
    assert entry.params["strength"] == 4.0
    assert entry.params["seed"] == ffmpeg_seed(effect_seed(context.seed, "pixel_perturb"))


def test_pixel_perturb_probability_skip_keeps_the_source_untouched() -> None:
    """A zero probability is an explicit skip, not a neutral filter."""
    plan = plan_pixel_perturb(
        _context(),
        PixelPerturbParams(
            pixel_perturb_probability_min=0.0,
            pixel_perturb_probability_max=0.0,
        ),
    )

    assert plan.filter_complex is None
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "probability_skip"
    assert "strength" not in entry.params


def test_texture_plans_are_deterministic_and_seed_sensitive() -> None:
    """The same seed replays every draw; another seed changes the graph."""
    first = plan_texture_effect(_context(seed=31), NoiseMainParams())
    second = plan_texture_effect(_context(seed=31), NoiseMainParams())
    other = plan_texture_effect(_context(seed=32), NoiseMainParams())

    assert first.filter_complex == second.filter_complex
    assert first.filter_complex != other.filter_complex


def test_pixel_stage_adds_one_canonical_prefix_for_untagged_sources() -> None:
    """An untagged source gets exactly one explicit canonical conversion."""
    plan = plan_pixel_perturb(
        _context(canonical=False, tagged=False),
        PixelPerturbParams(
            pixel_perturb_probability_min=0.0,
            pixel_perturb_probability_max=0.0,
        ),
    )

    assert plan.filter_complex is not None
    assert plan.filter_complex.startswith(
        "[vin]scale=in_color_matrix=bt709:out_color_matrix=bt709:"
        "in_range=tv:out_range=tv,format=yuv420p"
    )
    assert plan.filter_complex.count("scale=") == 1


def test_canonical_context_skips_the_conversion_prefix() -> None:
    """A pixel stage after a color stage must not convert the frame again."""
    plan = plan_texture_effect(_context(canonical=True), NoiseMainParams())

    assert plan.filter_complex is not None
    assert "scale=" not in plan.filter_complex


def test_texture_group_rejects_duplicates_and_unknown_names() -> None:
    """Malformed groups fail before a single shared draw is consumed."""
    context = _context()
    with pytest.raises(EngineError) as duplicate:
        plan_texture_group(
            context,
            (("noise_main", NoiseMainParams()), ("noise_main", NoiseMainParams())),
        )
    assert duplicate.value.code == "invalid_job"

    with pytest.raises(EngineError) as unknown:
        plan_texture_group(context, (("sparkle", NoiseMainParams()),))
    assert unknown.value.code == "unknown_effect"

    with pytest.raises(EngineError) as mismatch:
        plan_texture_effect(context, ParticlesParams())
    assert mismatch.value.code == "invalid_effect"


def test_texture_effect_models_expose_the_donor_defaults() -> None:
    """The registry models expose the donor bounds and default-off switches."""
    assert NoiseMainParams().noise_main_min == 5
    assert NoiseMainParams().noise_main_max == 12
    assert ParticlesParams().particles_enabled is False
    assert UnsharpParams().unsharp_min == -0.7
    assert UnsharpParams().unsharp_max == 1.3
