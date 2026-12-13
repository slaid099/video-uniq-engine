"""Unit tests for zoom breathing, camera jitter and rotation wobble."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from video_uniq_engine.effects.camera import (
    generate_segments,
    plan_camera_jitter,
    plan_rotation_wobble,
    plan_zoom_breathing,
)
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.schemas.effect.params import (
    CameraJitterParams,
    RotationWobbleParams,
    ZoomBreathingParams,
)
from video_uniq_engine.schemas.media.models import MediaInfo


def _context(
    *,
    width: int = 320,
    height: int = 240,
    duration: float = 6.0,
    seed: int = 9,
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


def test_generate_segments_is_ordered_and_inside_the_timeline() -> None:
    """Active segments are short, ordered and separated by donor gaps."""
    rng = random.Random(4)
    segments = generate_segments(6.0, 0.2, 0.5, 0.2, 0.5, rng)

    assert segments
    previous_end = 0.0
    for start, end in segments:
        assert 0.0 <= start < end <= 6.0
        assert end - start >= 0.1
        assert start >= previous_end
        previous_end = end


def test_generate_segments_returns_nothing_for_a_tiny_timeline() -> None:
    """A timeline shorter than one minimum segment has no active window."""
    assert generate_segments(0.05, 0.2, 0.5, 0.2, 0.5, random.Random(1)) == []


def test_generate_segments_terminates_when_no_progress_is_possible() -> None:
    """Zero duration and gap cannot spin forever without advancing the cursor."""
    assert generate_segments(6.0, 0.0, 0.0, 0.0, 0.0, random.Random(1)) == []


@pytest.mark.parametrize(
    ("planner", "params"),
    [
        (
            plan_zoom_breathing,
            ZoomBreathingParams(
                zoom_breathing_duration_intensity_min=0.0,
                zoom_breathing_duration_intensity_max=0.0,
                zoom_breathing_gap_intensity_min=0.0,
                zoom_breathing_gap_intensity_max=0.0,
            ),
        ),
        (
            plan_camera_jitter,
            CameraJitterParams(
                camera_jitter_duration_intensity_min=0.0,
                camera_jitter_duration_intensity_max=0.0,
                camera_jitter_gap_intensity_min=0.0,
                camera_jitter_gap_intensity_max=0.0,
            ),
        ),
        (
            plan_rotation_wobble,
            RotationWobbleParams(
                rotation_wobble_duration_intensity_min=0.0,
                rotation_wobble_duration_intensity_max=0.0,
                rotation_wobble_gap_intensity_min=0.0,
                rotation_wobble_gap_intensity_max=0.0,
            ),
        ),
    ],
)
def test_camera_effects_treat_zero_duration_and_gap_as_a_no_op(
    planner: object,
    params: object,
) -> None:
    """All-zero camera timing skips instead of hanging the planner."""
    plan = planner(_context(), params)  # type: ignore[operator]

    assert plan.filter_complex is None
    assert plan.qc_profile.expected_geometry == plan.geometry


def test_zoom_breathing_uses_frame_evaluated_scale_and_even_crop() -> None:
    """Breathing scale is evaluated per frame and cropped to an even size."""
    plan = plan_zoom_breathing(_context(), ZoomBreathingParams())

    assert plan.filter_complex is not None
    assert "scale=w='trunc(iw*(" in plan.filter_complex
    assert ":eval=frame," in plan.filter_complex
    assert "crop='max(2,min(iw,320))'" in plan.filter_complex
    assert "'max(2,min(ih,240))'" in plan.filter_complex
    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)


def test_camera_jitter_overscans_before_cropping() -> None:
    """Jitter shifts a crop inside an overscan, never the frame edge."""
    plan = plan_camera_jitter(_context(), CameraJitterParams())

    assert plan.filter_complex is not None
    assert plan.filter_complex.startswith("[vin]scale=")
    assert "crop='max(2,min(iw,320))'" in plan.filter_complex
    assert "'max(2,min(ih,240))'" in plan.filter_complex
    assert "sin(t*" in plan.filter_complex and "cos(t*" in plan.filter_complex
    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)


def test_rotation_wobble_uses_a_cover_scale_and_even_crop() -> None:
    """Wobble rotates only inside a scale that covers the largest angle."""
    plan = plan_rotation_wobble(_context(), RotationWobbleParams())

    assert plan.filter_complex is not None
    assert plan.filter_complex.startswith("[vin]scale=")
    assert "rotate='" in plan.filter_complex
    assert "crop=320:240" in plan.filter_complex
    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)


def test_camera_effects_skip_when_no_segment_fits() -> None:
    """A too-short clip plans an even no-op instead of a broken graph."""
    context = _context(duration=0.05)
    plans = [
        plan_zoom_breathing(context, ZoomBreathingParams()),
        plan_camera_jitter(context, CameraJitterParams()),
        plan_rotation_wobble(context, RotationWobbleParams()),
    ]

    for plan in plans:
        assert plan.filter_complex is None
        assert plan.qc_profile.expected_geometry == plan.geometry


def test_camera_effects_survive_a_tiny_frame() -> None:
    """Small frames keep clamped crop expressions and an even geometry."""
    context = _context(width=4, height=4, duration=1.0)
    plans = [
        plan_zoom_breathing(context, ZoomBreathingParams()),
        plan_camera_jitter(context, CameraJitterParams()),
        plan_rotation_wobble(context, RotationWobbleParams()),
    ]

    for plan in plans:
        assert plan.geometry is not None
        assert (plan.geometry.width, plan.geometry.height) == (4, 4)
        if plan.filter_complex is not None:
            assert "'max(2,min(iw,4))'" in plan.filter_complex
            assert "'max(2,min(ih,4))'" in plan.filter_complex


def test_camera_plans_are_seed_deterministic() -> None:
    """The same seed replays a graph, another seed changes it."""
    for planner, params in (
        (plan_zoom_breathing, ZoomBreathingParams()),
        (plan_camera_jitter, CameraJitterParams()),
        (plan_rotation_wobble, RotationWobbleParams()),
    ):
        first = planner(_context(seed=3), params)
        second = planner(_context(seed=3), params)
        other = planner(_context(seed=4), params)

        assert first.filter_complex == second.filter_complex
        assert first.filter_complex != other.filter_complex
