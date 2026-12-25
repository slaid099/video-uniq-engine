"""Unit tests for the deterministic ``time_trim`` interval planner."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from video_uniq_engine.effects import merge_qc_profiles, plan_effect
from video_uniq_engine.effects.params import effect_seed
from video_uniq_engine.effects.temporal_draws import frame_count, trimmed_frame_count
from video_uniq_engine.effects.time_trim import (
    TrimDecision,
    compute_time_trim,
    plan_time_trim,
)
from video_uniq_engine.qc.timeline import timeline_checks
from video_uniq_engine.schemas.effect.models import EffectContext
from video_uniq_engine.schemas.effect.timeline_params import TimeTrimParams
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo

_FPS = 30.0
_DURATION = 3.0
_FRAMES = 90


def _source(*, frames: int = _FRAMES, fps: float = _FPS) -> MediaInfo:
    """Build one probe result for planning."""
    duration = frames / fps
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=duration,
        width=320,
        height=240,
        fps=fps,
        nominal_fps=fps,
        video_duration=duration,
        audio_duration=duration,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        frame_count=frames,
    )


def _context(
    seed: int,
    *,
    duration: float = _DURATION,
    fps: float = _FPS,
    frames: int | None = None,
    audio: float | None = None,
    has_audio: bool = True,
) -> EffectContext:
    """Build one stage context with an exact input interval."""
    return EffectContext(
        source=_source(),
        input_duration=duration,
        seed=seed,
        strip_fps=True,
        has_audio=has_audio,
        input_frames=frame_count(duration, fps) if frames is None else frames,
        input_fps=fps,
        input_audio_duration=duration if audio is None else audio,
    )


def _params(**overrides: object) -> TimeTrimParams:
    """Build donor-second parameters with symmetric 0.25-0.5 s trims."""
    return TimeTrimParams(**overrides)


def test_seed_namespace_is_seed_plus_1300() -> None:
    """The trim stream keeps the donor namespace."""
    assert effect_seed(7, "time_trim") == 1307


def test_seconds_mode_replays_the_donor_draw_order() -> None:
    """Start is drawn before end from the seconds ranges."""
    seed = 12345
    rng = random.Random(effect_seed(seed, "time_trim"))
    expected_start = rng.uniform(0.25, 0.50)
    expected_end = rng.uniform(0.25, 0.50)

    decision = compute_time_trim(100.0, _params(), seed)

    assert decision.applied is True
    assert decision.start == pytest.approx(expected_start)
    assert decision.end == pytest.approx(expected_end)
    assert decision.output_duration == pytest.approx(100.0 - expected_start - expected_end)


def test_zero_seconds_max_falls_back_to_intensity_of_duration() -> None:
    """Both zero maxima switch to duration fractions in the same order."""
    seed = 99
    params = _params(
        time_trim_start_seconds_min=0.0,
        time_trim_start_seconds_max=0.0,
        time_trim_end_seconds_min=0.0,
        time_trim_end_seconds_max=0.0,
    )
    rng = random.Random(effect_seed(seed, "time_trim"))
    expected_start = _DURATION * rng.uniform(0.007, 0.017)
    expected_end = _DURATION * rng.uniform(0.007, 0.017)

    decision = compute_time_trim(_DURATION, params, seed)

    assert decision.start == pytest.approx(expected_start)
    assert decision.end == pytest.approx(expected_end)


def test_seconds_mode_takes_priority_when_either_max_is_positive() -> None:
    """Any positive seconds range keeps the absolute interval mode."""
    seed = 5
    params = _params(
        time_trim_end_seconds_min=0.0,
        time_trim_end_seconds_max=0.0,
    )
    rng = random.Random(effect_seed(seed, "time_trim"))
    expected_start = rng.uniform(0.25, 0.50)

    decision = compute_time_trim(_DURATION, params, seed)

    assert decision.start == pytest.approx(expected_start)
    assert decision.end == 0.0


def test_total_trim_is_capped_at_twenty_five_percent() -> None:
    """A draw above the cap is scaled down proportionally."""
    params = _params(
        time_trim_start_seconds_min=1.0,
        time_trim_start_seconds_max=1.0,
        time_trim_end_seconds_min=2.0,
        time_trim_end_seconds_max=2.0,
    )

    decision = compute_time_trim(4.0, params, 42)

    assert decision.applied is True
    assert decision.start + decision.end == pytest.approx(1.0)
    assert decision.start == pytest.approx(1.0 / 3.0)
    assert decision.end == pytest.approx(2.0 / 3.0)
    assert decision.output_duration == pytest.approx(3.0)


def test_zero_draw_is_an_explicit_no_change() -> None:
    """A stream that draws no trim cannot claim an interval."""
    params = _params(
        time_trim_start_seconds_min=0.0,
        time_trim_start_seconds_max=0.0,
        time_trim_end_seconds_min=0.0,
        time_trim_end_seconds_max=0.0,
        time_trim_start_intensity_min=0.0,
        time_trim_start_intensity_max=0.0,
        time_trim_end_intensity_min=0.0,
        time_trim_end_intensity_max=0.0,
    )

    decision = compute_time_trim(_DURATION, params, 42)

    assert decision == TrimDecision(0.0, 0.0, _DURATION, False, "no_change")


def test_disabled_effect_consumes_no_draw() -> None:
    """A disabled trim is an identity plan."""
    decision = compute_time_trim(_DURATION, _params(time_trim_enabled=False), 42)

    assert decision == TrimDecision(0.0, 0.0, _DURATION, False, "disabled")


@pytest.mark.parametrize("duration", [0.0, 0.05, 0.1])
def test_input_at_or_below_the_minimum_is_an_explicit_skip(duration: float) -> None:
    """An input of 0.1 s or less cannot be trimmed safely."""
    decision = compute_time_trim(duration, _params(), 42)

    assert decision.applied is False
    assert decision.reason == "insufficient_duration"
    assert decision.start == 0.0
    assert decision.end == 0.0


def test_cap_leaving_less_than_the_minimum_output_is_a_skip() -> None:
    """A duration just above 0.1 s can lose too much to keep 0.1 s."""
    params = _params(
        time_trim_start_seconds_min=0.02,
        time_trim_start_seconds_max=0.02,
        time_trim_end_seconds_min=0.02,
        time_trim_end_seconds_max=0.02,
    )

    decision = compute_time_trim(0.11, params, 42)

    assert decision.applied is False
    assert decision.reason == "insufficient_duration"


def test_plan_carries_the_input_interval_and_qc_expectations() -> None:
    """An applied interval exposes ``-ss/-t`` and exact audio/video lengths."""
    seed = 12345
    decision = compute_time_trim(_DURATION, _params(), seed)
    assert decision.applied is True

    plan = plan_time_trim(_context(seed), _params())

    assert plan.source_start == pytest.approx(decision.start)
    assert plan.source_duration == pytest.approx(decision.output_duration)
    assert plan.expected_duration == pytest.approx(decision.output_duration)
    assert plan.qc_profile.expected_frame_count == trimmed_frame_count(
        decision.output_duration,
        _FPS,
    )
    assert plan.qc_profile.expected_fps == _FPS
    assert plan.qc_profile.expected_audio_duration == pytest.approx(decision.output_duration)
    assert plan.qc_profile.source_start == pytest.approx(decision.start)
    assert plan.qc_profile.frame_count_tolerance == 1
    assert plan.applied_effects is not None
    params = plan.applied_effects[0].params
    assert params["source_start"] == round(decision.start, 6)
    assert params["source_duration"] == round(decision.output_duration, 6)
    assert params["input_interval"] is True
    assert params["trim_fraction"] == pytest.approx(
        (decision.start + decision.end) / _DURATION,
        abs=1e-6,
    )


def test_skipped_plan_carries_no_stale_interval() -> None:
    """A no-op trim must not seek the input."""
    plan = plan_time_trim(_context(42, duration=0.1), _params())

    assert plan.source_start == 0.0
    assert plan.source_duration is None
    assert plan.expected_duration == 0.1
    assert plan.filter_complex is None
    assert plan.qc_profile.source_start == 0.0
    assert plan.applied_effects is not None
    assert plan.applied_effects[0].reason == "insufficient_duration"


def test_skipped_trim_reports_the_frame_count_without_failing() -> None:
    """Without a seek a one-frame loss is reported as a warning."""
    plan = plan_time_trim(_context(42, duration=0.1), _params())
    merged = merge_qc_profiles([plan])

    assert plan.qc_profile.frame_count_tolerance == 0
    assert merged.frame_count_tolerance == 0
    checks = timeline_checks(_source(frames=3), merged, actual_frame_count=2)
    frame_count_check = next(check for check in checks if check.name == "frame_count")
    assert frame_count_check.status == "warn"


def test_plan_uses_the_incoming_fps_and_audio_length() -> None:
    """After another stage the trim keeps that stage's rate and audio length."""
    seed = 12345
    params = _params(time_trim_end_seconds_min=0.0, time_trim_end_seconds_max=0.0)
    decision = compute_time_trim(0.25, params, seed)
    assert decision.applied is True

    plan = plan_time_trim(
        _context(seed, duration=0.25, fps=120.0, frames=30, audio=0.5),
        params,
    )

    assert plan.expected_duration == pytest.approx(decision.output_duration)
    assert plan.qc_profile.expected_fps == 120.0
    assert plan.qc_profile.expected_frame_count == trimmed_frame_count(
        decision.output_duration,
        120.0,
    )
    assert plan.qc_profile.expected_audio_duration == pytest.approx(
        min(0.5, decision.start + decision.output_duration) - decision.start
    )


def test_plan_reports_no_audio_when_the_source_has_none() -> None:
    """A silent source has no audio expectation."""
    plan = plan_time_trim(_context(12345, has_audio=False), _params())

    assert plan.qc_profile.expected_audio_duration is None


def test_registry_plans_time_trim_through_the_same_stream() -> None:
    """The registered effect and the direct planner agree."""
    seed = 7
    direct = plan_time_trim(_context(seed), _params())
    registered = plan_effect(
        ProfileEffect(name="time_trim", params=_params().model_dump(mode="json")),
        _context(seed),
    )

    assert registered.qc_profile.expect is None
    assert registered == direct
