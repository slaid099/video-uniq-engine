"""Unit tests of the integrity-only sweep skip policy."""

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
    """A broken integrity measurement must fail the sweep, not skip."""
    case = _case("brightness")

    assert disallowed_skips({"reason": "cropdetect_unavailable"}, case) == [
        "cropdetect_unavailable"
    ]
    assert disallowed_skips({"reason": "frame_sampling_unavailable"}, case) == [
        "frame_sampling_unavailable"
    ]


def test_retired_skip_reasons_are_not_allowed() -> None:
    """Reasons from removed quality checks are no longer part of the sweep."""
    case = _case("brightness")

    for reason in ("retired_metric_unavailable", "retired_not_applicable", "retired_no_subject"):
        assert disallowed_skips({"reason": reason}, case) == [reason]


def test_static_source_skip_is_scoped_to_the_static_fixture() -> None:
    """Only the uniformly green fixture may skip freeze detection."""
    static = _case("aspect_ratio_fill", fixture="vertical_green_source")
    standard = _case("aspect_ratio_fill")
    record = {"reason": "static_source"}

    assert "static_source" in allowed_skips(static)
    assert disallowed_skips(record, standard) == ["static_source"]


def test_timeline_effect_may_warn_on_unmapped_source_frames() -> None:
    """A retimed timeline may warn when no reliable source frame exists."""
    speed = _case("speed")
    brightness = _case("brightness")

    assert allowed_warnings(speed) == {"uniform_frames": frozenset({"source_frame_unmapped"})}
    assert allowed_warnings(brightness) == {}


def test_required_checks_include_every_integrity_guard() -> None:
    """Integrity picture and audio guards are mandatory sweep checks."""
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
