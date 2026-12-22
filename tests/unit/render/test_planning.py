"""Unit tests for effect planning edge cases and composition guards."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Literal

import pytest

from video_uniq_engine.effects import EffectContext, EffectPlan, plan_effect_group
from video_uniq_engine.effects.effect_order import effect_groups
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import frames
from video_uniq_engine.render.planning import (
    _merge_timeline,
    _validate_duration,
    plan_profile,
)
from video_uniq_engine.render.profiles import Profile, build_profile
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import Segment


def _media(
    *,
    pix_fmt: str | None = "yuv420p",
    color_range: str | None = "tv",
    colorspace: str | None = "bt709",
) -> MediaInfo:
    """Build a small source description for planning."""
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=2.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=2.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        pix_fmt=pix_fmt,
        color_range=color_range,
        colorspace=colorspace,
    )


def _plan(
    *,
    segments: tuple[Segment, ...] | None = None,
    duration: float = 2.0,
) -> EffectPlan:
    """Build a minimal effect plan for direct planning tests."""
    audio: Literal["preserve", "drop"] = "preserve"
    return EffectPlan(
        segments=segments,
        filter_complex=None,
        expected_duration=duration,
        geometry=None,
        qc_profile=QcProfile(temporal_mapping="identity", audio=audio),
    )


def test_plan_profile_rejects_an_empty_recipe() -> None:
    """An empty profile is a permanent recipe error."""
    profile = Profile(id="test/empty", recipe_version="0" * 64, effects=())

    with pytest.raises(EngineError) as excinfo:
        plan_profile(_media(), profile, 42, "7.0.2")

    assert excinfo.value.code == "invalid_job"


def test_plan_profile_rejects_duplicate_effect_names() -> None:
    """A raw registry entry cannot bypass the duplicate-effect contract."""
    effect = ProfileEffect(name="segment_speed", params={})
    profile = Profile(id="test/dup", recipe_version="0" * 64, effects=(effect, effect))

    with pytest.raises(EngineError) as excinfo:
        plan_profile(_media(), profile, 42, "7.0.2")

    assert excinfo.value.code == "invalid_job"


def test_black_flash_windows_stay_in_prepass_time_with_later_speed() -> None:
    """A later speed stage maps output time back to the prepass before windows."""
    source = replace(_media(), duration=6.0, video_duration=6.0, audio_duration=6.0)
    profile = build_profile(
        "test/black-flash-speed",
        (
            ProfileEffect(name="micro_cuts", params={"micro_cuts_mode": "black_flash"}),
            ProfileEffect(name="speed", params={"speed_min": 2.0, "speed_max": 2.0}),
        ),
    )

    plan = plan_profile(source, profile, 42, "8.0.0")
    qc_profile = plan.qc_profile
    window = qc_profile.intentional_solid_windows[0]
    mapped = tuple(
        frames.map_output_time_to_prepass(
            time,
            plan.segments or (),
            frame_timelines=qc_profile.frame_timelines,
        )
        for time in (window.start / 2.0, window.end / 2.0)
    )

    assert plan.segments is None
    assert qc_profile.temporal_mapping == "identity"
    assert qc_profile.frame_timelines
    assert mapped[0] == pytest.approx(window.start, abs=1 / 60)
    assert mapped[1] == pytest.approx(window.end, abs=1 / 30)


def test_merge_timeline_rejects_multiple_temporal_effects() -> None:
    """A profile can declare at most one source-timeline map."""
    segments = (Segment(start=0.0, end=2.0, speed=1.0),)

    with pytest.raises(EngineError) as excinfo:
        _merge_timeline(_plan(segments=segments), segments, False)

    assert excinfo.value.code == "invalid_job"


def test_merge_timeline_rejects_a_late_temporal_effect() -> None:
    """A temporal effect must precede any effect that changes duration."""
    segments = (Segment(start=0.0, end=2.0, speed=1.0),)

    with pytest.raises(EngineError) as excinfo:
        _merge_timeline(_plan(segments=segments), None, True)

    assert excinfo.value.code == "invalid_job"


@pytest.mark.parametrize("duration", [0.0, -1.0, float("nan"), float("inf")])
def test_validate_duration_rejects_unusable_output_timelines(duration: float) -> None:
    """A plan cannot promise an unusable output duration."""
    with pytest.raises(EngineError) as excinfo:
        _validate_duration(_plan(duration=duration), "test")

    assert excinfo.value.code == "invalid_job"


def _color_profile() -> Profile:
    """Build a profile whose color effects are separated by a geometry effect."""
    return build_profile(
        "test/color-order",
        (
            ProfileEffect(
                name="brightness",
                params={"brightness_min": 1.05, "brightness_max": 1.05},
            ),
            ProfileEffect(name="rotate", params={}),
            ProfileEffect(
                name="contrast",
                params={"contrast_min": 1.15, "contrast_max": 1.15},
            ),
        ),
    )


def test_plan_profile_collects_every_color_effect_into_one_stage() -> None:
    """Non-adjacent color effects still share one donor RNG stream and one eq."""
    plan = plan_profile(_media(), _color_profile(), 42, "7.0.2")

    assert len(plan.plans) == 2
    color_graph = plan.plans[0].filter_complex or ""
    assert color_graph.count("eq=") == 1
    assert "brightness=0.050000" in color_graph
    assert "contrast=1.150000" in color_graph
    assert "rotate" in (plan.plans[1].filter_complex or "")
    assert {entry.name for entry in plan.effects} == {"brightness", "rotate", "contrast"}
    assert plan.qc_profile.color_adjusted is True
    assert plan.qc_profile.output_color is not None


def test_color_group_is_reproducible_for_the_same_seed() -> None:
    """The same profile and seed produce byte-identical graph strings."""
    first = plan_profile(_media(), _color_profile(), 42, "7.0.2")
    second = plan_profile(_media(), _color_profile(), 42, "7.0.2")
    other = plan_profile(_media(), _color_profile(), 43, "7.0.2")

    assert [stage.filter_complex for stage in first.plans] == [
        stage.filter_complex for stage in second.plans
    ]
    assert [stage.filter_complex for stage in first.plans] != [
        stage.filter_complex for stage in other.plans
    ]


def test_skipped_compositing_stage_keeps_the_color_contract() -> None:
    """A skipped overlay must not hide a full-range source from the color stage."""
    profile = build_profile(
        "test/overlay-skip-color",
        (
            ProfileEffect(
                name="overlay",
                params={
                    "overlay_probability_min": 0.0,
                    "overlay_probability_max": 0.0,
                },
            ),
            ProfileEffect(
                name="brightness",
                params={"brightness_min": 1.1, "brightness_max": 1.1},
            ),
        ),
    )

    plan = plan_profile(
        _media(pix_fmt="yuvj420p", color_range="pc"),
        profile,
        42,
        "8.0.0",
    )

    skipped_graph = plan.plans[0].filter_complex or ""
    assert plan.plans[0].qc_profile.output_color is not None
    assert skipped_graph.startswith(
        "[vin]scale=in_color_matrix=bt709:out_color_matrix=bt709:"
        "in_range=pc:out_range=tv,format=yuv420p"
    )
    assert (plan.plans[1].filter_complex or "").startswith("[vin]eq=")
    assert plan.qc_profile.output_color is not None


def test_color_group_places_the_stage_at_the_first_color_entry() -> None:
    """Profile order decides where the single color stage sits among effects."""
    profile = _color_profile()

    groups = effect_groups(profile.effects, 42)

    assert [[effect.name for effect in group] for group in groups] == [
        ["brightness", "contrast"],
        ["rotate"],
    ]


def test_plan_effect_group_rejects_a_non_color_multi_effect_stage() -> None:
    """Only color effects may be merged into one stage."""
    effects = (
        ProfileEffect(name="rotate", params={}),
        ProfileEffect(name="crop", params={}),
    )
    context = EffectContext(
        source=_media(),
        input_duration=2.0,
        seed=42,
        strip_fps=False,
        has_audio=True,
    )

    with pytest.raises(EngineError) as excinfo:
        plan_effect_group(effects, context)

    assert excinfo.value.code == "invalid_job"


def test_plan_profile_rejects_a_duplicate_color_effect() -> None:
    """A raw duplicate color entry cannot bypass the duplicate contract."""
    effect = ProfileEffect(name="brightness", params={})
    profile = Profile(
        id="test/dup-color",
        recipe_version="0" * 64,
        effects=(effect, effect),
    )

    with pytest.raises(EngineError) as excinfo:
        plan_profile(_media(), profile, 42, "7.0.2")

    assert excinfo.value.code == "invalid_job"
