"""Unit tests for effect planning edge cases and composition guards."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import pytest

from video_uniq_engine.effects import EffectPlan
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.planning import (
    _merge_timeline,
    _validate_duration,
    plan_profile,
)
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import Segment


def _media() -> MediaInfo:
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
