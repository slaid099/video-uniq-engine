"""Unit tests for job, request and result schemas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from video_uniq_engine.schemas.job.models import Job, RenderRequest, SegmentSpeedParams
from video_uniq_engine.schemas.result.models import (
    AppliedEffect,
    ErrorInfo,
    OverlayReport,
    QcCheck,
    RenderResult,
    Segment,
    TimingsMs,
)


def _effect(**param_overrides: Any) -> dict[str, Any]:
    """Build one well-formed effect entry with optional parameter overrides."""
    params: dict[str, Any] = {
        "intensity_min": 0.04,
        "intensity_max": 0.08,
        "factor_min": 0.96,
        "factor_max": 1.04,
        "distribution": "uniform",
    }
    params.update(param_overrides)
    return {"name": "segment_speed", "params": params}


def _job_payload(**overrides: Any) -> dict[str, Any]:
    """Build a valid legacy job document with optional top-level overrides."""
    payload: dict[str, Any] = {
        "schema_version": 1,
        "input": "/tmp/input.mp4",
        "output": "/tmp/output.mp4",
        "seed": 42,
        "recipe": {"effects": [_effect()]},
    }
    payload.update(overrides)
    return payload


def _completed_payload(**overrides: Any) -> dict[str, Any]:
    """Build a valid completed result document with optional overrides."""
    params = SegmentSpeedParams().model_dump()
    payload: dict[str, Any] = {
        "schema_version": 2,
        "status": "completed",
        "engine_version": "0.1.0",
        "engine_commit": "abc123",
        "input_path": "/tmp/input.mp4",
        "output_path": "/tmp/output.mp4",
        "repeat_command": "video-uniq-engine render --seed 42 --input /tmp/input.mp4",
        "ffmpeg_version": "7.0.2",
        "profile": "test/profile",
        "recipe_version": "c" * 64,
        "copy_index": 3,
        "attempt": 1,
        "seed": 42,
        "source_sha256": "a" * 64,
        "output_sha256": "b" * 64,
        "duration_before": 2.0,
        "duration_after": 2.0,
        "expected_duration": 2.0,
        "segments": [{"start": 0.0, "end": 2.0, "speed": 1.0}],
        "filter_complex": "[0:v:0]trim=start=0:end=2[c]",
        "params": params,
        "effects": [
            {
                "name": "segment_speed",
                "params": params,
                "applied": True,
                "reason": None,
            }
        ],
        "qc": {"passed": True, "checks": [], "suspicious_timestamps": []},
        "timings_ms": {"probe": 1, "render": 2, "qc": 3, "total": 6},
        "error": None,
    }
    payload.update(overrides)
    return payload


@pytest.mark.parametrize(
    "payload",
    [
        _job_payload(input="relative/input.mp4"),
        _job_payload(output="relative/output.mp4"),
        _job_payload(seed=1.5),
        _job_payload(seed="42"),
        _job_payload(seed=True),
        _job_payload(schema_version=2),
        _job_payload(recipe={"effects": []}),
        _job_payload(recipe={"effects": [_effect(), _effect()]}),
        _job_payload(recipe={"effects": [{"name": "unknown", "params": {}}]}),
        _job_payload(recipe={"effects": [_effect(distribution="power_law")]}),
        _job_payload(recipe={"effects": [_effect(intensity_min=0.0)]}),
        _job_payload(recipe={"effects": [_effect(intensity_min=0.2, intensity_max=0.1)]}),
        _job_payload(recipe={"effects": [_effect(intensity_max=1.0)]}),
        _job_payload(recipe={"effects": [_effect(factor_min=0.49)]}),
        _job_payload(recipe={"effects": [_effect(factor_max=2.01)]}),
        _job_payload(recipe={"effects": [_effect(factor_min=1.1, factor_max=1.0)]}),
        _job_payload(recipe={"effects": [_effect(intensity_min=float("nan"))]}),
        _job_payload(recipe={"effects": [_effect(extra="value")]}),
        _job_payload(extra="value"),
    ],
)
def test_invalid_jobs_are_rejected_before_render(payload: dict[str, Any]) -> None:
    """Malformed or out-of-contract legacy jobs fail schema validation."""
    with pytest.raises(ValidationError):
        Job.model_validate(payload)


def test_job_defaults_match_the_documented_parameters() -> None:
    """Omitting params applies the documented default ranges."""
    job = Job.model_validate(_job_payload(recipe={"effects": [{"name": "segment_speed"}]}))
    params = job.recipe.effects[0].params

    assert params.intensity_min == 0.04
    assert params.intensity_max == 0.08
    assert params.factor_min == 0.96
    assert params.factor_max == 1.04
    assert params.distribution == "uniform"


def _request_payload(**overrides: Any) -> dict[str, Any]:
    """Build a valid production request document."""
    payload: dict[str, Any] = {
        "schema_version": 2,
        "input": "/tmp/input.mp4",
        "output": "/tmp/output.mp4",
        "profile": "test/profile",
        "copy_index": 3,
        "attempt": 1,
        "result": "/tmp/result.json",
    }
    payload.update(overrides)
    return payload


def test_request_accepts_cli_strings_and_defaults_to_v2() -> None:
    """The new request has an explicit version and parses CLI integer strings."""
    request = RenderRequest.model_validate(
        _request_payload(copy_index="3", attempt="1", schema_version=2)
    )

    assert request.schema_version == 2
    assert request.copy_index == 3
    assert request.attempt == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"input": "relative.mp4"},
        {"output": "relative.mp4"},
        {"result": "relative.json"},
        {"profile": ""},
        {"copy_index": -1},
        {"attempt": -1},
        {"copy_index": "three"},
        {"attempt": 1.5},
        {"seed": -1},
        {"seed": 2**64},
        {"seed": 1.5},
        {"seed": "42"},
        {"seed": True},
        {"schema_version": 1},
        {"overlay_manifest": "relative-manifest.json"},
        {"extra": "value"},
    ],
)
def test_request_rejects_invalid_cli_arguments(overrides: dict[str, Any]) -> None:
    """Invalid copy indexes, attempts and schemas never reach render planning."""
    with pytest.raises(ValidationError):
        RenderRequest.model_validate(_request_payload(**overrides))


def test_request_seed_defaults_and_accepts_full_unsigned_range() -> None:
    """The seed is optional and strict within the unsigned 64-bit range."""
    default = RenderRequest.model_validate(_request_payload())
    zero = RenderRequest.model_validate(_request_payload(seed=0))
    maximum = RenderRequest.model_validate(_request_payload(seed=2**64 - 1))

    assert default.seed is None
    assert zero.seed == 0
    assert maximum.seed == 2**64 - 1
    assert default.overlay_manifest is None


def test_request_accepts_optional_overlay_manifest_absolute_path() -> None:
    """The overlay manifest stays optional and uses the absolute path contract."""
    default = RenderRequest.model_validate(_request_payload())
    configured = RenderRequest.model_validate(
        _request_payload(overlay_manifest="/tmp/overlay-manifest.json")
    )

    assert default.overlay_manifest is None
    assert configured.overlay_manifest == Path("/tmp/overlay-manifest.json")


def test_segment_validates_bounds_and_speed() -> None:
    """Segments need forward finite boundaries and a valid tempo range."""
    assert Segment(start=0.0, end=1.0, speed=0.5).speed == 0.5
    assert Segment(start=0.0, end=1.0, speed=2.0).speed == 2.0
    with pytest.raises(ValidationError):
        Segment(start=1.0, end=1.0, speed=1.0)
    with pytest.raises(ValidationError):
        Segment(start=0.0, end=1.0, speed=0.49)
    with pytest.raises(ValidationError):
        Segment(start=float("nan"), end=1.0, speed=1.0)


def test_qc_check_rejects_unknown_status() -> None:
    """The QC status vocabulary is closed."""
    with pytest.raises(ValidationError):
        QcCheck(name="decode", status="maybe", details="")  # type: ignore[arg-type]


def test_timings_reject_negative_values() -> None:
    """Stage timings are non-negative milliseconds."""
    with pytest.raises(ValidationError):
        TimingsMs(probe=-1, render=0, qc=0, total=0)


def test_completed_result_requires_all_render_fields() -> None:
    """A completed result without QC, hashes or effect details is invalid."""
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(qc=None))
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(output_sha256=None))
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(effects=[]))
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(recipe_version=None))
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(engine_commit=""))
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(input_path=None))
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(output_path=None))
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(repeat_command=None))


def test_completed_result_requires_passing_qc() -> None:
    """A completed manifest never reports a failing QC report."""
    failed_qc = {"passed": False, "checks": [], "suspicious_timestamps": []}
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(qc=failed_qc))


def test_completed_result_cannot_carry_an_error() -> None:
    """A successful result never includes an error object."""
    error = {"code": "boom", "message": "boom", "retryable": True, "step": "render"}
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(error=error))


def test_failed_result_requires_an_error() -> None:
    """A failed result always explains the failure category and retryability."""
    failed = _completed_payload(
        status="failed",
        error={
            "code": "qc_failed",
            "message": "quality control failed",
            "retryable": True,
            "step": "qc",
        },
    )
    result = RenderResult.model_validate(failed)

    assert result.status == "failed"
    assert result.error is not None
    assert result.error.code == "qc_failed"
    assert result.error.retryable is True
    with pytest.raises(ValidationError):
        RenderResult.model_validate({**failed, "error": None})
    with pytest.raises(ValidationError):
        RenderResult.model_validate(
            {
                **failed,
                "error": {
                    "code": "qc_failed",
                    "message": "no retryability",
                    "step": "qc",
                },
            }
        )


def test_error_info_requires_retryability() -> None:
    """Every failure carries an explicit retryable flag and fixed step."""
    info = ErrorInfo(
        code="ffmpeg_timeout",
        message="timed out",
        retryable=True,
        step="render",
    )

    assert info.retryable is True
    assert info.step == "render"
    with pytest.raises(ValidationError):
        ErrorInfo(code="ffmpeg_timeout", message="timed out", step="render")
    with pytest.raises(ValidationError):
        ErrorInfo(code="ffmpeg_timeout", message="timed out", retryable=True)
    with pytest.raises(ValidationError):
        ErrorInfo(
            code="ffmpeg_timeout",
            message="timed out",
            retryable=True,
            step="unknown",
        )


def test_applied_effect_reason_contract() -> None:
    """Applied effects carry no reason; skipped effects always carry one."""
    applied = AppliedEffect(name="segment_speed", params={}, applied=True)
    skipped = AppliedEffect(name="segment_speed", params={}, applied=False, reason="unsupported")

    assert applied.reason is None
    assert skipped.reason == "unsupported"
    with pytest.raises(ValidationError):
        AppliedEffect(name="segment_speed", params={}, applied=False)
    with pytest.raises(ValidationError):
        AppliedEffect(name="segment_speed", params={}, applied=True, reason="unused")


def test_completed_result_round_trips_to_json() -> None:
    """The v2 result model serializes to plain JSON values."""
    result = RenderResult.model_validate(_completed_payload())
    dumped = result.model_dump(mode="json")

    assert dumped["schema_version"] == 2
    assert dumped["status"] == "completed"
    assert dumped["profile"] == "test/profile"
    assert dumped["effects"][0]["applied"] is True
    assert dumped["params"]["distribution"] == "uniform"
    assert dumped["segments"][0]["speed"] == 1.0
    assert dumped["overlay"] is None


def test_completed_result_with_overlay_report_is_strict() -> None:
    """Overlay outcomes are typed, optional and reject unknown fields."""
    report = OverlayReport(
        manifest_sha256="a" * 64,
        decision="apply",
        asset_id="rain_01",
        asset_sha256="b" * 64,
        params={"roll": 0.5},
    )
    result = RenderResult.model_validate({**_completed_payload(), "overlay": report})

    assert result.overlay == report
    assert result.model_dump(mode="json")["overlay"]["asset_id"] == "rain_01"
    with pytest.raises(ValidationError):
        OverlayReport(
            manifest_sha256="a" * 64,
            decision="apply",
            extra="value",  # type: ignore[call-arg]
        )


def test_completed_result_allows_identity_segments() -> None:
    """A duration-preserving profile may publish a null segment map."""
    result = RenderResult.model_validate(_completed_payload(segments=None))

    assert result.segments is None
