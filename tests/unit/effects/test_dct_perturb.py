"""Unit tests for the DCT perturbation pre-pass planner."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.effects import merge_qc_profiles
from video_uniq_engine.effects.dct_perturb import plan_dct_perturb
from video_uniq_engine.effects.params import effect_seed
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.schemas.effect.params import DctPerturbParams
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry, OutputColor


def _context(
    *,
    width: int = 320,
    height: int = 240,
    seed: int = 41,
    colorspace: str | None = "bt709",
    color_range: str | None = "tv",
) -> EffectContext:
    """Build an effect context for a synthetic source."""
    source = MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=5.0,
        width=width,
        height=height,
        fps=25.0,
        nominal_fps=25.0,
        video_duration=5.0,
        audio_duration=5.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        pix_fmt="yuv420p",
        color_range=color_range,
        colorspace=colorspace,
    )
    return EffectContext(
        source=source,
        input_duration=5.0,
        seed=seed,
        strip_fps=True,
        has_audio=True,
    )


def _params(**overrides: object) -> DctPerturbParams:
    """Build parameters with the probability skip forced off."""
    values: dict[str, object] = {
        "dct_perturb_channel_skip_min": 0.0,
        "dct_perturb_channel_skip_max": 0.0,
    }
    values.update(overrides)
    return DctPerturbParams.model_validate(values)


def test_dct_perturb_plans_a_streaming_prepass_and_crops_geometry() -> None:
    """The active branch declares the pipe, the cropped geometry and one entry."""
    context = _context(width=322, height=243)
    plan = plan_dct_perturb(context, _params(dct_perturb_block_size=8))

    assert plan.prepass_dct is not None
    assert plan.prepass_filter_complex is None
    assert plan.filter_complex is None
    assert plan.geometry == Geometry(width=320, height=240)
    assert plan.expected_duration == 5.0
    prepass = plan.prepass_dct
    assert (prepass.width, prepass.height) == (320, 240)
    assert prepass.fps == 25.0
    assert prepass.video_duration == 5.0
    assert prepass.has_audio is True
    assert prepass.input_matrix == "bt709"
    assert prepass.input_range == "tv"
    assert prepass.seed == effect_seed(context.seed, "dct_perturb")
    entry = plan.applied_effects[0]
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["seed"] == prepass.seed


def test_dct_perturb_normalizes_untagged_input_to_the_engine_contract() -> None:
    """Untagged input is interpreted as the engine BT.709/tv contract."""
    plan = plan_dct_perturb(_context(colorspace=None, color_range=None), _params())

    assert plan.prepass_dct is not None
    assert plan.prepass_dct.input_matrix == "bt709"
    assert plan.prepass_dct.input_range == "tv"


def test_dct_perturb_channel_skip_is_an_explicit_noop() -> None:
    """A probability hit skips the effect with a stable reason."""
    plan = plan_dct_perturb(
        _context(),
        DctPerturbParams(
            dct_perturb_channel_skip_min=1.0,
            dct_perturb_channel_skip_max=1.0,
        ),
    )

    assert plan.prepass_dct is None
    assert plan.geometry == Geometry(width=320, height=240)
    assert plan.filter_complex is None
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "channel_skip"
    assert plan.qc_profile.output_color == OutputColor()


def test_dct_perturb_rejects_frames_smaller_than_one_block() -> None:
    """A source smaller than the block size is a reasoned no-op."""
    plan = plan_dct_perturb(_context(width=4, height=4), _params(dct_perturb_block_size=8))

    assert plan.prepass_dct is None
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "source_too_small"


def test_dct_perturb_zero_strength_is_an_explicit_noop() -> None:
    """A zero strength never spawns the pipe."""
    plan = plan_dct_perturb(
        _context(),
        _params(dct_perturb_strength_min=0.0, dct_perturb_strength_max=0.0),
    )

    assert plan.prepass_dct is None
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "zero_strength"


@pytest.mark.parametrize(
    ("block_size", "freq"),
    [
        (2, None),
        (3, 0.8),
    ],
)
def test_dct_perturb_empty_mask_is_an_explicit_noop(
    block_size: int,
    freq: float | None,
) -> None:
    """An empty high-frequency mask never claims an active pass."""
    overrides: dict[str, object] = {"dct_perturb_block_size": block_size}
    if freq is not None:
        overrides["dct_perturb_freq_threshold_min"] = freq
        overrides["dct_perturb_freq_threshold_max"] = freq
    plan = plan_dct_perturb(_context(), _params(**overrides))

    assert plan.prepass_dct is None
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "empty_mask"


def test_dct_perturb_class_skip_keeps_the_class_geometry() -> None:
    """A skipped pre-pass leaves the class frame and never crops to the source."""
    from dataclasses import replace

    class_frame = Geometry(width=1080, height=1920)
    context = replace(_context(width=240, height=320), geometry=class_frame)
    plan = plan_dct_perturb(
        context,
        DctPerturbParams(
            dct_perturb_channel_skip_min=1.0,
            dct_perturb_channel_skip_max=1.0,
        ),
    )

    assert plan.prepass_dct is None
    assert plan.geometry == class_frame
    assert plan.qc_profile.expected_geometry == class_frame
    assert "crop=" not in (plan.filter_complex or "")


def test_dct_perturb_plans_are_deterministic_and_seed_sensitive() -> None:
    """The same seed replays the skip roll, strength and threshold."""
    first = plan_dct_perturb(_context(seed=11), _params())
    second = plan_dct_perturb(_context(seed=11), _params())
    other = plan_dct_perturb(_context(seed=12), _params())

    assert first.prepass_dct == second.prepass_dct
    assert first.applied_effects[0].params == second.applied_effects[0].params
    assert first.prepass_dct != other.prepass_dct


def test_dct_perturb_odd_block_size_keeps_an_even_cropped_geometry() -> None:
    """A crop to an odd block multiple still passes the merged QC contract."""
    plan = plan_dct_perturb(
        _context(width=322, height=242),
        _params(dct_perturb_block_size=3),
    )

    assert plan.prepass_dct is not None
    assert (plan.prepass_dct.width, plan.prepass_dct.height) == (318, 240)
    assert plan.geometry == Geometry(width=318, height=240)
    assert merge_qc_profiles((plan,)).expected_geometry == Geometry(width=318, height=240)


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (8, 8)])
def test_dct_perturb_keeps_block_aligned_geometry(width: int, height: int) -> None:
    """A block-aligned frame keeps every row, including a single block."""
    plan = plan_dct_perturb(
        _context(width=width, height=height),
        _params(dct_perturb_block_size=8),
    )

    assert plan.prepass_dct is not None
    assert (plan.prepass_dct.width, plan.prepass_dct.height) == (width, height)
    assert plan.geometry == Geometry(width=width, height=height)
    assert merge_qc_profiles((plan,)).expected_geometry == Geometry(width=width, height=height)
    assert plan.applied_effects[0].applied is True
    assert plan.applied_effects[0].reason is None


def test_dct_perturb_skip_normalizes_an_odd_source_before_merge() -> None:
    """A skipped odd source becomes an even crop instead of failing QC."""
    plan = plan_dct_perturb(
        _context(width=321, height=240),
        DctPerturbParams(
            dct_perturb_channel_skip_min=1.0,
            dct_perturb_channel_skip_max=1.0,
        ),
    )

    assert plan.prepass_dct is None
    assert plan.filter_complex == "[vin]crop=320:240,format=yuv420p[vout]"
    assert plan.geometry == Geometry(width=320, height=240)
    assert plan.qc_profile.output_color == OutputColor()
    assert merge_qc_profiles((plan,)).expected_geometry == Geometry(width=320, height=240)
    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "channel_skip"


def test_dct_perturb_skip_canonicalizes_a_full_range_source() -> None:
    """A skipped full-range source still reaches the BT.709/tv contract."""
    plan = plan_dct_perturb(
        _context(color_range="pc"),
        DctPerturbParams(
            dct_perturb_channel_skip_min=1.0,
            dct_perturb_channel_skip_max=1.0,
        ),
    )

    assert plan.prepass_dct is None
    assert plan.qc_profile.output_color == OutputColor()
    assert plan.filter_complex is not None
    assert "in_range=pc:out_range=tv" in plan.filter_complex
    assert plan.filter_complex.endswith("format=yuv420p[vout]")
