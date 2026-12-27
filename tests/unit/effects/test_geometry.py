"""Unit tests for rotate, crop, pad and aspect-ratio fill planning."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from video_uniq_engine.effects.geometry import (
    aspect_ratio_fill_filter,
    plan_aspect_ratio_fill,
    plan_crop,
    plan_pad,
    plan_rotate,
    rotate_filter,
)
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.schemas.effect.params import (
    AspectRatioFillParams,
    CropParams,
    PadParams,
    RotateParams,
)
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.utils.geometry import (
    MIN_CROP_DIM,
    ceil_even,
    clamp_blur_radius,
    clamp_crop_expr,
    even_dimension,
    even_size,
    rotation_cover_scale,
)


def _context(
    *,
    width: int = 320,
    height: int = 240,
    duration: float = 6.0,
    seed: int = 7,
    has_audio: bool = True,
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
        audio_duration=duration if has_audio else None,
        video_streams=1,
        audio_streams=1 if has_audio else 0,
        other_streams=0,
    )
    return EffectContext(
        source=source,
        input_duration=duration,
        seed=seed,
        strip_fps=True,
        has_audio=has_audio,
    )


def test_clamp_crop_expr_stays_inside_the_runtime_frame() -> None:
    """The helper clamps planned constants to the actual frame size."""
    assert MIN_CROP_DIM == 2
    assert clamp_crop_expr(320) == "max(2,min(iw,320))"
    assert clamp_crop_expr(240, axis="h") == "max(2,min(ih,240))"
    assert clamp_crop_expr(320, shrink=4) == "max(2,min(iw-4,316))"


def test_even_dimension_helpers_never_return_odd_values() -> None:
    """Every planned frame dimension is even and at least two pixels."""
    assert even_dimension(321) == 320
    assert even_dimension(3) == 2
    assert even_dimension(1) == 2
    assert ceil_even(321) == 322
    assert ceil_even(1) == 2
    assert even_size(321, 241) == (320, 240)
    assert even_size(2, 4) == (2, 4)


@pytest.mark.parametrize(
    ("width", "height", "angle"),
    [
        (320, 240, 5.0),
        (240, 320, -5.0),
        (320, 240, 95.0),
        (320, 240, 120.0),
        (320, 240, 180.0),
        (240, 320, 95.0),
        (240, 320, 120.0),
        (240, 320, 180.0),
    ],
)
def test_rotation_cover_scale_contains_the_rotated_frame(
    width: int,
    height: int,
    angle: float,
) -> None:
    """Scaling by the helper keeps the rotated crop fully covered."""
    radians = math.radians(angle)
    cover = rotation_cover_scale(width, height, angle)

    assert width * cover >= width * abs(math.cos(radians)) + height * abs(math.sin(radians)) - 1e-9
    assert height * cover >= width * abs(math.sin(radians)) + height * abs(math.cos(radians)) - 1e-9
    assert cover >= 1.0
    assert rotation_cover_scale(width, height, 0.0) == 1.0
    assert rotation_cover_scale(width, height, 180.0) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        rotation_cover_scale(0, 240, 5.0)


def test_rotate_filter_crops_an_even_frame() -> None:
    """Rotation scales with the minimal cover and crops back to even size."""
    graph = rotate_filter(320, 240, 5.0)

    assert graph is not None
    assert graph.startswith("[vin]scale=")
    assert "rotate=" in graph and "fillcolor=black@0" in graph
    assert "crop=320:240" in graph
    assert graph.endswith("[vout]")
    assert rotate_filter(320, 240, 0.0) is None
    assert rotate_filter(321, 240, 0.0) == "[vin]crop=320:240[vout]"
    odd_rotate = rotate_filter(321, 240, 5.0)
    assert odd_rotate is not None and "crop=320:240" in odd_rotate


def test_plan_rotate_keeps_visible_tilt_and_even_geometry() -> None:
    """A non-zero seed angle is visible, while the output stays even."""
    plan = plan_rotate(_context(), RotateParams(rotate_min=4.0, rotate_max=5.0))

    assert plan.filter_complex is not None
    assert "rotate=" in plan.filter_complex
    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)
    assert plan.expected_duration == 6.0


def test_plan_rotate_normalizes_an_odd_source() -> None:
    """An odd source is cropped to even dimensions through the rotation."""
    plan = plan_rotate(_context(width=321, height=241), RotateParams())

    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)
    assert plan.filter_complex is not None and "crop=320:240" in plan.filter_complex


def test_plan_rotate_zero_angle_normalizes_an_odd_source() -> None:
    """A zero-degree rotation still crops the odd frame to an even output."""
    plan = plan_rotate(
        _context(width=321, height=240),
        RotateParams(rotate_min=0.0, rotate_max=0.0),
    )

    assert plan.filter_complex == "[vin]crop=320:240[vout]"
    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)
    assert plan.qc_profile.expected_geometry == plan.geometry


def test_plan_crop_clamps_to_the_runtime_frame() -> None:
    """Crop uses the shared clamp expression and an even output size."""
    plan = plan_crop(_context(), CropParams(crop_min=10, crop_max=50))

    assert plan.filter_complex is not None
    assert "max(2,min(iw" in plan.filter_complex
    assert "'max(2,min(ih" in plan.filter_complex
    assert plan.geometry is not None
    assert plan.geometry.width % 2 == 0 and plan.geometry.height % 2 == 0
    assert plan.geometry.width <= 320 and plan.geometry.height <= 240


def test_plan_crop_survives_a_tiny_source() -> None:
    """A crop larger than the frame still produces a valid two-pixel crop."""
    plan = plan_crop(_context(width=4, height=4), CropParams())

    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (2, 2)
    assert plan.filter_complex is not None and "max(2,min(iw" in plan.filter_complex


def test_plan_pad_keeps_an_even_output_frame() -> None:
    """Odd source sizes and odd padding both normalize to even output."""
    plan = plan_pad(_context(width=321, height=241), PadParams(pad_min=5, pad_max=6))

    assert plan.geometry is not None
    assert plan.geometry.width % 2 == 0 and plan.geometry.height % 2 == 0
    assert plan.geometry.width > 321 and plan.geometry.height > 241
    assert plan.filter_complex is not None and plan.filter_complex.startswith("[vin]pad=")


def test_aspect_without_target_is_a_noop() -> None:
    """No explicit target means no resize and no ratio change."""
    even = plan_aspect_ratio_fill(_context(), AspectRatioFillParams())
    odd = plan_aspect_ratio_fill(_context(width=321, height=240), AspectRatioFillParams())

    assert even.filter_complex is None
    assert even.geometry is not None
    assert (even.geometry.width, even.geometry.height) == (320, 240)
    assert odd.filter_complex == "[vin]crop=320:240[vout]"


def test_aspect_with_target_builds_cover_background_and_contain_foreground() -> None:
    """The target resize keeps the foreground contained over a blur cover."""
    plan = plan_aspect_ratio_fill(
        _context(),
        AspectRatioFillParams(target_width=360, target_height=360),
    )

    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (360, 360)
    graph = plan.filter_complex
    assert graph is not None
    assert "[vin]split=2[bgsrc][fgsrc]" in graph
    assert "force_original_aspect_ratio=increase" in graph
    assert "force_original_aspect_ratio=decrease" in graph
    assert "boxblur=luma_radius=" in graph
    assert "overlay=(main_w-overlay_w)/2:(main_h-overlay_h)/2" in graph
    assert graph.endswith("format=yuv420p[vout]")


def test_aspect_filter_can_skip_optional_blur_and_extra_scale() -> None:
    """Zero blur and unit scale factor drop their optional stages."""
    graph = aspect_ratio_fill_filter(320, 240, blur_sigma=0, scale_factor=1.0)

    assert "boxblur" not in graph
    assert "scale=384:288" not in graph
    assert graph.count("force_original_aspect_ratio=") == 2


def test_aspect_on_a_tiny_target_has_a_safe_blur_radius() -> None:
    """The blur radius stays inside the luma plane even for 4x4 targets."""
    plan = plan_aspect_ratio_fill(
        _context(),
        AspectRatioFillParams(target_width=4, target_height=4),
    )

    assert plan.filter_complex is not None
    assert "boxblur=luma_radius=1:" in plan.filter_complex


@pytest.mark.parametrize(
    ("width", "height", "radius", "expected"),
    [
        (1080, 1920, 50.0, 50.0),
        (4, 4, 50.0, 1.0),
        (2, 2, 50.0, 0.0),
        (320, 240, 0.0, 0.0),
        (320, 240, -5.0, 0.0),
        (320, 240, float("inf"), 0.0),
        (320, 240, float("nan"), 0.0),
        (0, 240, 50.0, 0.0),
    ],
)
def test_clamp_blur_radius_keeps_the_smaller_frame_side(
    width: int,
    height: int,
    radius: float,
    expected: float,
) -> None:
    """A safe blur never exceeds ``(min(w, h) - 1) // 2`` nor goes negative."""
    assert clamp_blur_radius(width, height, radius) == expected


@pytest.mark.parametrize(
    ("planner", "params"),
    [
        (plan_rotate, RotateParams()),
        (plan_crop, CropParams()),
        (plan_pad, PadParams()),
        (plan_aspect_ratio_fill, AspectRatioFillParams(target_width=360, target_height=360)),
    ],
)
def test_geometry_plans_are_deterministic(planner: object, params: object) -> None:
    """The same request plans the same graph; another seed plans another one."""
    first = planner(_context(seed=7), params)  # type: ignore[operator]
    second = planner(_context(seed=7), params)  # type: ignore[operator]
    other = planner(_context(seed=8), params)  # type: ignore[operator]

    assert first.filter_complex == second.filter_complex
    assert first.geometry == second.geometry
    assert first.filter_complex != other.filter_complex


def test_geometry_plans_match_their_declared_qc_geometry() -> None:
    """Every geometry planner declares the geometry that QC will enforce."""
    plans = [
        plan_rotate(_context(), RotateParams()),
        plan_crop(_context(), CropParams()),
        plan_pad(_context(), PadParams()),
        plan_aspect_ratio_fill(
            _context(),
            AspectRatioFillParams(target_width=320, target_height=320),
        ),
    ]

    for plan in plans:
        assert plan.qc_profile.expected_geometry == plan.geometry
        assert plan.geometry is not None
        assert plan.geometry.width % 2 == 0 and plan.geometry.height % 2 == 0
