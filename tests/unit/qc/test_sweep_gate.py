"""Unit tests of the objective sweep skip policy."""

from __future__ import annotations

from tests.fixtures.effect_matrix import SweepCase
from tests.fixtures.sweep_gate import allowed_skips, allowed_warnings, disallowed_skips


def _case(effect: str, fixture: str = "synthetic_source") -> SweepCase:
    """Build one matrix case without rendering it."""
    return SweepCase(effect=effect, mode="baseline", params={}, fixture=fixture)


def test_technical_measurement_skip_is_rejected_for_a_standard_case() -> None:
    """A broken cropdetect must fail the sweep, not switch the metric off."""
    case = _case("brightness")

    assert disallowed_skips(
        {"reason": "cropdetect_unavailable"},
        case,
        vmaf_ready=True,
    ) == ["cropdetect_unavailable"]
    assert disallowed_skips(
        {"reason": "ssim_unavailable,psnr_unavailable"},
        case,
        vmaf_ready=True,
    ) == ["ssim_unavailable", "psnr_unavailable"]


def test_missing_time_map_is_allowed_only_for_a_timeline_effect() -> None:
    """A duration-changing effect justifies a missing map; a color one does not."""
    timeline = _case("speed")
    standard = _case("brightness")
    record = {"reason": "time_map_required"}

    assert disallowed_skips(record, timeline, vmaf_ready=True) == []
    assert disallowed_skips(record, standard, vmaf_ready=True) == ["time_map_required"]


def test_static_source_skip_is_scoped_to_the_static_fixture() -> None:
    """Only the uniformly green fixture may skip freeze detection."""
    static = _case("aspect_ratio_fill", fixture="vertical_green_source")
    standard = _case("aspect_ratio_fill")
    record = {"reason": "static_source"}

    assert "static_source" in allowed_skips(static, vmaf_ready=True)
    assert disallowed_skips(record, standard, vmaf_ready=True) == ["static_source"]


def test_vmaf_skip_requires_a_missing_tool() -> None:
    """An available libvmaf must report a score, not silently skip."""
    case = _case("brightness")
    record = {"reason": "vmaf_unavailable"}

    assert disallowed_skips(record, case, vmaf_ready=False) == []
    assert disallowed_skips(record, case, vmaf_ready=True) == ["vmaf_unavailable"]


def test_timeline_effect_may_warn_on_the_disabled_frame_comparison() -> None:
    """A retimed timeline cannot map every sampled frame back to the source."""
    speed = _case("speed")
    brightness = _case("brightness")

    assert allowed_warnings(speed) == {"uniform_frames": frozenset({"time_map_required"})}
    assert allowed_warnings(brightness) == {}
