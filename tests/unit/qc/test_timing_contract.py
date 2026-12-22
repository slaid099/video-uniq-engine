"""Timing contract tests for segment speed, speed and frame repeat plans."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.qc import checks, frames, metrics
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import build_profile
from video_uniq_engine.schemas.effect.models import ProfilePlan
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.result.models import QcReport
from video_uniq_engine.utils import ffmpeg

_SEGMENT_SPEED_PARAMS = {
    "intensity_min": 0.04,
    "intensity_max": 0.08,
    "factor_min": 0.90,
    "factor_max": 1.10,
}


def _source() -> MediaInfo:
    """Build a 120-frame, 30 fps source description for planning."""
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=4.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=4.0,
        audio_duration=4.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )


def _source_probe() -> MediaInfo:
    """Build the probed source returned to QC."""
    return MediaInfo(
        path=Path("/tmp/source.mp4"),
        duration=4.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=4.0,
        audio_duration=4.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )


def _plan(effect_name: str) -> ProfilePlan:
    """Plan one duration-changing effect on the shared source."""
    params = {
        "segment_speed": _SEGMENT_SPEED_PARAMS,
        "speed": {"speed_min": 1.25, "speed_max": 1.25},
        "frame_repeat": {
            "frame_repeat_probability_min": 1.0,
            "frame_repeat_probability_max": 1.0,
        },
    }[effect_name]
    profile = build_profile(
        f"test/{effect_name}",
        (ProfileEffect(name=effect_name, params=params),),
    )
    return plan_profile(_source(), profile, 0, "8.0.0")


def _ordinary(count: int = 4) -> NDArray[np.uint8]:
    """Return sampled frames that are neither solid-colored nor near-black."""
    sample = np.zeros((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), dtype=np.uint8)
    rows = np.arange(frames.SAMPLE_SIZE, dtype=np.uint8).reshape(1, frames.SAMPLE_SIZE, 1)
    columns = np.arange(frames.SAMPLE_SIZE, dtype=np.uint8).reshape(1, 1, frames.SAMPLE_SIZE)
    sample[:, :, :, 0] = (rows * 3) % 255
    sample[:, :, :, 1] = (columns * 5) % 255
    sample[:, :, :, 2] = ((rows + columns) * 2) % 255
    return sample


def _install_mocks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every guard check deterministic and non-failing."""
    video = metrics.VideoMetrics(
        black=(),
        freeze=(),
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,) * 4, ydif=(1.0,) * 4),
    )
    monkeypatch.setattr(metrics, "measure_video", lambda path: video)
    monkeypatch.setattr(
        metrics,
        "measure_audio",
        lambda path: metrics.AudioMetrics(-20.0, -1.0, -15.0),
    )
    monkeypatch.setattr(
        ffmpeg,
        "run_ffmpeg",
        lambda args: subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b""),
    )
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary())


def _output_probe(
    plan: ProfilePlan,
    *,
    duration: float | None = None,
    fps: float | None = None,
    nominal_fps: float | None = None,
) -> MediaInfo:
    """Build the probed output with optional out-of-plan defects."""
    expected_duration = plan.expected_duration
    expected_fps = plan.qc_profile.expected_fps or 30.0
    actual_fps = expected_fps if fps is None else fps
    audio_duration = plan.qc_profile.expected_audio_duration
    if audio_duration is None:
        audio_duration = expected_duration
    return MediaInfo(
        path=Path("/tmp/output.mp4"),
        duration=expected_duration if duration is None else duration,
        width=320,
        height=240,
        fps=actual_fps,
        nominal_fps=actual_fps if nominal_fps is None else nominal_fps,
        video_duration=expected_duration,
        audio_duration=audio_duration,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )


def _run_plan_qc(
    monkeypatch: pytest.MonkeyPatch,
    plan: ProfilePlan,
    *,
    duration: float | None = None,
    fps: float | None = None,
    nominal_fps: float | None = None,
    actual_frame_count: int | None = None,
) -> QcReport:
    """Run QC on a planned output with optional injected defects."""
    _install_mocks(monkeypatch)
    count = plan.qc_profile.expected_frame_count
    return checks.run_qc(
        source=_source_probe(),
        output=_output_probe(plan, duration=duration, fps=fps, nominal_fps=nominal_fps),
        segments=plan.segments,
        expected_duration=plan.expected_duration,
        input_sha256="a" * 64,
        output_sha256="b" * 64,
        qc_profile=plan.qc_profile,
        actual_frame_count=count if actual_frame_count is None else actual_frame_count,
    )


def _status(report: QcReport, name: str) -> str:
    """Return the status of one named QC check."""
    return next(check.status for check in report.checks if check.name == name)


def _assert_planned_timing_passes(monkeypatch: pytest.MonkeyPatch, plan: ProfilePlan) -> None:
    """Check that a planned output passes rate, duration and frame count."""
    report = _run_plan_qc(monkeypatch, plan)

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"
    assert _status(report, "duration") == "pass"
    assert _status(report, "frame_count") == "pass"


def _assert_timing_defects_fail(monkeypatch: pytest.MonkeyPatch, plan: ProfilePlan) -> None:
    """Check that out-of-plan rate, duration and count each fail."""
    qc_profile = plan.qc_profile
    expected_fps = qc_profile.expected_fps or 30.0
    expected_count = qc_profile.expected_frame_count or 0
    tolerance = qc_profile.frame_count_tolerance
    bad_rate = _run_plan_qc(
        monkeypatch,
        plan,
        fps=expected_fps * 0.5,
        nominal_fps=expected_fps * 0.5,
    )
    bad_duration = _run_plan_qc(
        monkeypatch,
        plan,
        duration=plan.expected_duration + 1.0,
    )
    bad_count = _run_plan_qc(
        monkeypatch,
        plan,
        actual_frame_count=expected_count + tolerance + 2,
    )

    assert _status(bad_rate, "frame_rate") == "fail"
    assert _status(bad_duration, "duration") == "fail"
    assert _status(bad_count, "frame_count") == "fail"


def test_segment_speed_timing_contract_passes_planned_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The widened 0.90-1.10 segment plan passes planned timing checks."""
    plan = _plan("segment_speed")
    assert any(abs(segment.speed - 1.0) > 0.04 for segment in plan.segments or ())

    _assert_planned_timing_passes(monkeypatch, plan)


def test_segment_speed_timing_contract_rejects_defects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Segment speed fails frame rate, duration and count defects."""
    _assert_timing_defects_fail(monkeypatch, _plan("segment_speed"))


def test_speed_timing_contract_passes_planned_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A planned speed stage passes frame rate, duration and frame count."""
    _assert_planned_timing_passes(monkeypatch, _plan("speed"))


def test_speed_timing_contract_rejects_defects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A speed stage fails frame rate, duration and count defects."""
    _assert_timing_defects_fail(monkeypatch, _plan("speed"))


def test_frame_repeat_timing_contract_passes_planned_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A planned frame repeat passes frame rate, duration and frame count."""
    _assert_planned_timing_passes(monkeypatch, _plan("frame_repeat"))


def test_frame_repeat_timing_contract_rejects_defects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A frame repeat fails frame rate, duration and count defects."""
    _assert_timing_defects_fail(monkeypatch, _plan("frame_repeat"))
