"""Unit tests for always-on guard defaults, checks and serialization."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.metrics import FaceMetrics
from video_uniq_engine.schemas.qc.models import (
    DEFAULT_FACE_CONFIDENCE_RATIO_MIN,
    DEFAULT_FACE_MATCH_RATIO_MIN,
    DEFAULT_FACE_MAX_WIDTH,
    DEFAULT_FACE_PSNR_MIN,
    DEFAULT_FACE_SAMPLE_FPS,
    DEFAULT_FACE_SSIM_MIN,
    DEFAULT_PSNR_MIN,
    DEFAULT_SSIM_MIN,
    DEFAULT_VMAF_MIN,
    QcProfile,
    QcThresholdOverrides,
)
from video_uniq_engine.schemas.result.models import QcReport


def _info(*, path: str = "/tmp/output.mp4", audio_streams: int = 1) -> MediaInfo:
    """Build deterministic media info for check-level tests."""
    return MediaInfo(
        path=Path(path),
        duration=2.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=2.0 if audio_streams else None,
        video_streams=1,
        audio_streams=audio_streams,
        other_streams=0,
    )


def _video() -> metrics.VideoMetrics:
    """Return clean measured video metrics."""
    return metrics.VideoMetrics(
        black=(),
        freeze=(),
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,) * 4, ydif=(1.0,) * 4),
    )


def _passing_faces() -> FaceMetrics:
    """Return face measurements that clear every default threshold."""
    return FaceMetrics(
        status="ok",
        reason=None,
        no_faces=False,
        error=None,
        frames_compared=3,
        source_faces=3,
        output_faces=3,
        source_mean_confidence=4.0,
        output_mean_confidence=3.0,
        matched_regions=3,
        crop_ssim_mean=0.9,
        crop_ssim_min=0.85,
        crop_psnr_mean=25.0,
        crop_psnr_min=20.0,
    )


def _install_passing_metrics(monkeypatch: pytest.MonkeyPatch) -> None:
    """Install deterministic passing measurements for every always-on guard."""
    video = _video()
    faces = _passing_faces()
    monkeypatch.setattr(metrics, "measure_video", lambda path: video)
    monkeypatch.setattr(
        metrics, "measure_audio", lambda path: metrics.AudioMetrics(-20.0, -1.0, -15.0)
    )
    monkeypatch.setattr(metrics, "measure_ssim", lambda *args, **kwargs: 0.985)
    monkeypatch.setattr(metrics, "measure_psnr", lambda *args, **kwargs: 40.0)
    monkeypatch.setattr(metrics, "measure_vmaf", lambda *args, **kwargs: 99.0)
    monkeypatch.setattr(metrics, "vmaf_available", lambda: True)
    monkeypatch.setattr(metrics, "measure_faces", lambda *args, **kwargs: faces)
    monkeypatch.setattr(
        frames,
        "sample_frames",
        lambda path: np.full((3, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), 128, dtype=np.uint8),
    )


def test_metric_checks_run_every_guard_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A default profile runs every check and serializes its evidence."""
    _install_passing_metrics(monkeypatch)

    checks = metric_checks.metric_checks(_info(), _info(), QcProfile())

    assert {check.name for check in checks} == {
        "black_frames",
        "freeze",
        "flicker",
        "crop",
        "ssim",
        "psnr",
        "vmaf",
        "audio_level",
        "face_preservation",
    }
    assert all(check.status == "pass" for check in checks)
    report = QcReport(passed=True, checks=tuple(checks), suspicious_timestamps=())
    payload = json.loads(report.model_dump_json())
    names = [check["name"] for check in payload["checks"]]
    assert "face_preservation" in names
    face = next(check for check in payload["checks"] if check["name"] == "face_preservation")
    assert face["metrics"]["matched_regions"] == 3
    assert face["metrics"]["face_match_ratio_min"] == 0.6


def test_default_guard_thresholds_are_non_null_and_safe() -> None:
    """Defaults are positive constants shared by constants and QcProfile."""
    profile = QcProfile()

    assert (DEFAULT_SSIM_MIN, DEFAULT_PSNR_MIN, DEFAULT_VMAF_MIN) == (0.90, 30.0, 80.0)
    assert profile.ssim_min == DEFAULT_SSIM_MIN
    assert profile.psnr_min == DEFAULT_PSNR_MIN
    assert profile.vmaf_min == DEFAULT_VMAF_MIN
    assert profile.face_ssim_min == DEFAULT_FACE_SSIM_MIN == 0.70
    assert profile.face_psnr_min == DEFAULT_FACE_PSNR_MIN == 18.0
    assert profile.face_match_ratio_min == DEFAULT_FACE_MATCH_RATIO_MIN == 0.60
    assert profile.face_confidence_ratio_min == DEFAULT_FACE_CONFIDENCE_RATIO_MIN == 0.50
    assert profile.face_sample_fps == DEFAULT_FACE_SAMPLE_FPS == 1.0
    assert profile.face_max_width == DEFAULT_FACE_MAX_WIDTH == 320


@pytest.mark.parametrize(
    "overrides",
    [
        {"ssim_min": None},
        {"ssim_min": 0.0},
        {"ssim_min": -0.1},
        {"ssim_min": 0.05},
        {"psnr_min": None},
        {"psnr_min": 0.0},
        {"psnr_min": 1.0},
        {"vmaf_min": None},
        {"vmaf_min": -1.0},
        {"vmaf_min": 0.0},
        {"vmaf_min": 0.5},
        {"face_ssim_min": None},
        {"face_ssim_min": 0.0},
        {"face_ssim_min": 0.1},
        {"face_psnr_min": None},
        {"face_psnr_min": 0.0},
        {"face_psnr_min": 5.0},
        {"face_match_ratio_min": 0.0},
        {"face_match_ratio_min": 0.1},
        {"face_confidence_ratio_min": 0.0},
        {"face_confidence_ratio_min": 0.1},
        {"face_sample_fps": 0.0},
        {"face_max_width": 32},
    ],
)
def test_profile_rejects_disabled_or_invalid_thresholds(overrides: dict[str, object]) -> None:
    """A profile cannot null, zero out or place thresholds out of bounds."""
    with pytest.raises(ValidationError):
        QcProfile(**overrides)  # type: ignore[arg-type]


def test_threshold_overrides_reject_below_safe_floors() -> None:
    """Overrides are optional but cannot approach disabled zero thresholds."""
    assert QcThresholdOverrides().model_fields_set == set()
    accepted = QcThresholdOverrides(
        ssim_min=0.25,
        psnr_min=5.0,
        vmaf_min=1.0,
        face_ssim_min=0.5,
        face_psnr_min=10.0,
        face_match_ratio_min=0.3,
        face_confidence_ratio_min=0.25,
    )
    assert accepted.ssim_min == 0.25
    for field, value in (
        ("ssim_min", 0.24),
        ("psnr_min", 4.9),
        ("vmaf_min", 0.0),
        ("vmaf_min", 0.9),
        ("face_ssim_min", 0.49),
        ("face_psnr_min", 9.9),
        ("face_match_ratio_min", 0.29),
        ("face_confidence_ratio_min", 0.24),
    ):
        with pytest.raises(ValidationError):
            QcThresholdOverrides(**{field: value})  # type: ignore[arg-type]


def test_profile_override_changes_verdict_against_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit threshold override is applied to the same measurement."""
    monkeypatch.setattr(metrics, "measure_ssim", lambda *args, **kwargs: 0.85)

    failed = metric_checks.ssim_check(_info(), _info(), QcProfile())
    passed = metric_checks.ssim_check(_info(), _info(), QcProfile(ssim_min=0.80))

    assert failed.status == "fail"
    assert "SSIM" in failed.details
    assert failed.metrics["ssim_min"] == 0.90
    assert passed.status == "pass"
    assert passed.metrics["ssim_min"] == 0.80


@pytest.mark.parametrize(
    ("value", "status", "details"),
    [(0.75, "fail", "minimum 30.0"), (42.0, "pass", "minimum 30.0")],
)
def test_psnr_threshold_is_always_applied(
    monkeypatch: pytest.MonkeyPatch,
    value: float,
    status: str,
    details: str,
) -> None:
    """PSNR is compared against the non-null default without an expect block."""
    monkeypatch.setattr(metrics, "measure_psnr", lambda *args, **kwargs: value)

    check = metric_checks.psnr_check(_info(), _info(), QcProfile())

    assert check.status == status
    assert details in check.details


@pytest.mark.parametrize(
    ("value", "status"),
    [(70.0, "fail"), (90.0, "pass")],
)
def test_vmaf_threshold_is_applied_when_available(
    monkeypatch: pytest.MonkeyPatch,
    value: float,
    status: str,
) -> None:
    """An available libvmaf score is compared against the default threshold."""
    monkeypatch.setattr(metrics, "vmaf_available", lambda: True)
    monkeypatch.setattr(metrics, "measure_vmaf", lambda *args, **kwargs: value)

    check = metric_checks.vmaf_check(_info(), _info(), QcProfile())

    assert check.status == status
    assert check.metrics["vmaf_min"] == 80.0


def test_default_audio_guard_fails_clipping_and_silence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Clip and true silence fail under a bare QcProfile without expect."""
    for measured, expected in (
        (metrics.AudioMetrics(-18.0, 0.5, -18.0), "clips"),
        (metrics.AudioMetrics(-70.0, -70.0, -70.0), "silence"),
    ):
        monkeypatch.setattr(metrics, "measure_audio", lambda path, m=measured: m)

        check = metric_checks.audio_level_check(_info(), QcProfile())

        assert check.status == "fail"
        assert expected in check.details


def test_default_audio_guard_rejects_a_missing_stream() -> None:
    """A missing audio stream is a reasoned skip unless audio was dropped."""
    check = metric_checks.audio_level_check(_info(audio_streams=0), QcProfile())

    assert check.status == "skip"
    assert check.reason == "no_audio_stream"
