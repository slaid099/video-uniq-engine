"""Unit tests of the objective sweep skip policy."""

from __future__ import annotations

from tests.fixtures.effect_matrix import SweepCase
from tests.fixtures.sweep_gate import (
    REQUIRED_CHECKS,
    allowed_skips,
    allowed_warnings,
    disallowed_skips,
)


def _case(effect: str, fixture: str = "synthetic_source") -> SweepCase:
    """Build one matrix case without rendering it."""
    return SweepCase(effect=effect, mode="baseline", params={}, fixture=fixture)


def test_technical_measurement_skip_is_rejected_for_a_standard_case() -> None:
    """A broken cropdetect must fail the sweep, not switch the metric off."""
    case = _case("brightness")

    assert disallowed_skips(
        {"reason": "cropdetect_unavailable"},
        case,
    ) == ["cropdetect_unavailable"]
    assert disallowed_skips(
        {"reason": "frame_sampling_unavailable"},
        case,
    ) == ["frame_sampling_unavailable"]


def test_missing_time_map_is_never_a_skip_reason() -> None:
    """Integrity checks run on every timeline; no map is required."""
    timeline = _case("speed")
    standard = _case("brightness")
    record = {"reason": "time_map_required"}

    assert disallowed_skips(record, timeline) == ["time_map_required"]
    assert disallowed_skips(record, standard) == ["time_map_required"]


def test_static_source_skip_is_scoped_to_the_static_fixture() -> None:
    """Only the uniformly green fixture may skip freeze detection."""
    static = _case("aspect_ratio_fill", fixture="vertical_green_source")
    standard = _case("aspect_ratio_fill")
    record = {"reason": "static_source"}

    assert "static_source" in allowed_skips(static)
    assert disallowed_skips(record, standard) == ["static_source"]


def test_timeline_effect_has_no_special_warning_policy() -> None:
    """A retimed timeline keeps the same integrity checks without warnings."""
    speed = _case("speed")
    brightness = _case("brightness")

    assert allowed_warnings(speed) == {}
    assert allowed_warnings(brightness) == {}


def test_required_checks_include_every_integrity_guard() -> None:
    """Picture, timeline and audio integrity guards are mandatory."""
    assert {
        "audio_level",
        "black_frames",
        "crop",
        "duration",
        "flicker",
        "frame_rate",
        "frame_size",
        "freeze",
        "uniform_frames",
        "video_decode",
    } == REQUIRED_CHECKS
