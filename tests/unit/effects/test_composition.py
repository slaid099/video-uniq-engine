"""Unit tests for crop zoom and vignette planning."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.effects.composition import plan_crop_zoom, plan_vignette
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.schemas.effect.params import CropZoomParams, VignetteParams
from video_uniq_engine.schemas.media.models import MediaInfo


def _context(
    *,
    width: int = 320,
    height: int = 240,
    duration: float = 6.0,
    seed: int = 13,
) -> EffectContext:
    """Build an effect context for a synthetic source."""
    source = MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=duration,
        width=width,
        height=height,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=duration,
        audio_duration=duration,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )
    return EffectContext(
        source=source,
        input_duration=duration,
        seed=seed,
        strip_fps=True,
        has_audio=True,
    )


def test_crop_zoom_clamps_both_axes_and_scales_back() -> None:
    """The centred crop is bounded per axis and scaled to an even frame."""
    plan = plan_crop_zoom(_context(), CropZoomParams())

    assert plan.filter_complex is not None
    assert "crop='max(2,min(iw," in plan.filter_complex
    assert "min(ih," in plan.filter_complex
    assert "(iw-ow)/2:(ih-oh)/2" in plan.filter_complex
    assert plan.filter_complex.endswith(",scale=320:240[vout]")
    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)
    assert plan.qc_profile.expected_geometry == plan.geometry


def test_crop_zoom_survives_a_tiny_and_odd_frame() -> None:
    """Small and odd frames keep valid runtime-clamped crop expressions."""
    tiny = plan_crop_zoom(_context(width=4, height=4), CropZoomParams())
    odd = plan_crop_zoom(_context(width=321, height=241), CropZoomParams())

    assert tiny.filter_complex is not None and "min(ih,2)" in tiny.filter_complex
    assert tiny.geometry is not None
    assert (tiny.geometry.width, tiny.geometry.height) == (4, 4)
    assert odd.geometry is not None
    assert (odd.geometry.width, odd.geometry.height) == (320, 240)
    assert odd.filter_complex is not None and "scale=320:240" in odd.filter_complex


def test_vignette_probability_gate_can_skip() -> None:
    """A zero probability is a passthrough that still normalizes odd frames."""
    disabled = VignetteParams(vignette_probability_min=0.0, vignette_probability_max=0.0)
    even = plan_vignette(_context(), disabled)
    odd = plan_vignette(_context(width=321, height=241), disabled)

    assert even.filter_complex is None
    assert odd.filter_complex == "[vin]crop=320:240[vout]"
    assert even.geometry == odd.geometry


def test_vignette_uses_the_donor_angle_and_even_geometry() -> None:
    """A certain vignette keeps source geometry and derives the angle."""
    plan = plan_vignette(
        _context(),
        VignetteParams(vignette_probability_min=1.0, vignette_probability_max=1.0),
    )

    assert plan.filter_complex is not None
    assert "vignette=mode=forward:angle=PI/" in plan.filter_complex
    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)


@pytest.mark.parametrize(
    ("planner", "params"),
    [
        (plan_crop_zoom, CropZoomParams()),
        (
            plan_vignette,
            VignetteParams(vignette_probability_min=1.0, vignette_probability_max=1.0),
        ),
    ],
)
def test_composition_plans_are_seed_deterministic(planner: object, params: object) -> None:
    """The same seed replays a graph; another seed changes it."""
    first = planner(_context(seed=2), params)  # type: ignore[operator]
    second = planner(_context(seed=2), params)  # type: ignore[operator]
    other = planner(_context(seed=3), params)  # type: ignore[operator]

    assert first.filter_complex == second.filter_complex
    assert first.filter_complex != other.filter_complex
