"""Unit tests for dilation, erosion and edge detection."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.effects.frequency import (
    plan_frequency_effect,
    plan_frequency_group,
)
from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.params import (
    DilateParams,
    EdgeDetectParams,
    ErodeParams,
    ParticlesParams,
)
from video_uniq_engine.schemas.media.models import MediaInfo


def _context(*, width: int = 320, height: int = 240, seed: int = 13) -> EffectContext:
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
        canonical=True,
    )


def test_dilate_applies_a_seeded_threshold_on_one_chroma_free_plane() -> None:
    """The active dilation branch maps the donor threshold exactly."""
    plan = plan_frequency_effect(
        _context(),
        DilateParams(
            dilate_probability_min=1.0,
            dilate_probability_max=1.0,
            dilate_threshold_min=150,
            dilate_threshold_max=150,
        ),
    )

    assert plan.filter_complex == (
        "[vin]dilation=threshold0=150:threshold1=0:threshold2=0,format=yuv420p[vout]"
    )
    entry = plan.applied_effects[0]
    assert entry.applied is True
    assert entry.params["threshold"] == 150


def test_erode_applies_a_seeded_threshold() -> None:
    """The active erosion branch maps the donor threshold exactly."""
    plan = plan_frequency_effect(
        _context(),
        ErodeParams(
            erode_probability_min=1.0,
            erode_probability_max=1.0,
            erode_threshold_min=120,
            erode_threshold_max=120,
        ),
    )

    assert plan.filter_complex is not None
    assert "erosion=threshold0=120:threshold1=0:threshold2=0" in plan.filter_complex
    assert plan.applied_effects[0].applied is True


def test_morphology_probability_skip_is_explicit() -> None:
    """A zero probability records the skip instead of a neutral filter."""
    plan = plan_frequency_effect(
        _context(),
        DilateParams(
            dilate_probability_min=0.0,
            dilate_probability_max=0.0,
        ),
    )

    assert plan.filter_complex is None
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "probability_skip"
    assert "threshold" not in entry.params


def test_edge_detect_is_default_off() -> None:
    """The donor flag keeps the edge filter out of every default recipe."""
    plan = plan_frequency_effect(_context(), EdgeDetectParams())

    assert plan.filter_complex is None
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "disabled_by_default"


def test_edge_detect_enabled_always_runs_with_donor_ranges() -> None:
    """An explicit enable runs the wires filter; the donor zero probability is gone."""
    context = _context()
    rng = effect_rng(context.seed, "frequency")
    low = round(rng.uniform(0.05, 0.15), 6)
    high = round(rng.uniform(0.2, 0.4), 6)

    plan = plan_frequency_effect(context, EdgeDetectParams(edge_detect_enabled=True))

    assert plan.filter_complex is not None
    assert f"edgedetect=low={low:.6f}:high={high:.6f}:mode=wires" in plan.filter_complex
    entry = plan.applied_effects[0]
    assert entry.applied is True
    assert entry.params["mode"] == "wires"
    assert 0.05 <= entry.params["low"] <= 0.15
    assert 0.2 <= entry.params["high"] <= 0.4


def test_frequency_group_keeps_donor_draw_order_but_manifest_order() -> None:
    """Dilation is drawn before erosion regardless of profile order."""
    context = _context()
    plan = plan_frequency_group(
        context,
        (
            ("erode", ErodeParams(erode_probability_min=1.0, erode_probability_max=1.0)),
            ("dilate", DilateParams(dilate_probability_min=1.0, dilate_probability_max=1.0)),
        ),
    )

    assert plan.filter_complex is not None
    assert plan.filter_complex.index("dilation=") < plan.filter_complex.index("erosion=")
    assert [entry.name for entry in plan.applied_effects] == ["erode", "dilate"]


def test_frequency_plan_is_deterministic_and_seed_sensitive() -> None:
    """One seed replays both thresholds; another seed changes the graph."""
    params = DilateParams(
        dilate_probability_min=1.0,
        dilate_probability_max=1.0,
    )
    first = plan_frequency_effect(_context(seed=21), params)
    second = plan_frequency_effect(_context(seed=21), params)
    other = plan_frequency_effect(_context(seed=22), params)

    assert first.filter_complex == second.filter_complex
    assert first.filter_complex != other.filter_complex


def test_frequency_group_rejects_duplicates_and_unknown_names() -> None:
    """Malformed groups fail before the shared stream is consumed."""
    context = _context()
    with pytest.raises(EngineError) as duplicate:
        plan_frequency_group(
            context,
            (("dilate", DilateParams()), ("dilate", DilateParams())),
        )
    assert duplicate.value.code == "invalid_job"

    with pytest.raises(EngineError) as unknown:
        plan_frequency_group(context, (("sharpen", DilateParams()),))
    assert unknown.value.code == "unknown_effect"

    with pytest.raises(EngineError) as mismatch:
        plan_frequency_effect(context, ParticlesParams())
    assert mismatch.value.code == "invalid_effect"
