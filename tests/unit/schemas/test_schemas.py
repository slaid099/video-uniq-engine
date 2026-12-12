"""Unit tests for job and result schemas."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from video_uniq_engine.schemas.job.models import Job, SegmentSpeedParams
from video_uniq_engine.schemas.result.models import QcCheck, RenderResult, Segment, TimingsMs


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
    """Build a valid job document with optional top-level overrides."""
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
    payload: dict[str, Any] = {
        "schema_version": 1,
        "status": "completed",
        "engine_version": "0.1.0",
        "ffmpeg_version": "7.0.2",
        "seed": 42,
        "input_sha256": "a" * 64,
        "output_sha256": "b" * 64,
        "duration_before": 2.0,
        "duration_after": 2.0,
        "expected_duration": 2.0,
        "segments": [{"start": 0.0, "end": 2.0, "speed": 1.0}],
        "filter_complex": "[0:v:0]trim=start=0:end=2[c]",
        "params": SegmentSpeedParams().model_dump(),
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
    """Malformed or out-of-contract jobs fail schema validation."""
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
    """A completed result without QC or hashes is invalid."""
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(qc=None))
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(output_sha256=None))


def test_completed_result_cannot_carry_an_error() -> None:
    """A successful result never includes an error object."""
    with pytest.raises(ValidationError):
        RenderResult.model_validate(_completed_payload(error={"code": "boom", "message": "boom"}))


def test_failed_result_requires_an_error() -> None:
    """A failed result always explains the failure category."""
    failed = _completed_payload(
        status="failed",
        error={"code": "qc_failed", "message": "quality control failed"},
    )
    result = RenderResult.model_validate(failed)

    assert result.status == "failed"
    assert result.error is not None
    assert result.error.code == "qc_failed"
    with pytest.raises(ValidationError):
        RenderResult.model_validate({**failed, "error": None})


def test_completed_result_round_trips_to_json() -> None:
    """The result model serializes to plain JSON values."""
    result = RenderResult.model_validate(_completed_payload())
    dumped = result.model_dump(mode="json")

    assert dumped["status"] == "completed"
    assert dumped["params"]["distribution"] == "uniform"
    assert dumped["segments"][0]["speed"] == 1.0
