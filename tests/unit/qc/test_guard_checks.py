"""Unit tests for always-on integrity guard checks and strict serialization."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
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


def _install_passing_metrics(monkeypatch: pytest.MonkeyPatch) -> None:
    """Install deterministic passing integrity measurements."""
    video = _video()
    monkeypatch.setattr(metrics, "measure_video", lambda path: video)
    monkeypatch.setattr(
        metrics, "measure_audio", lambda path: metrics.AudioMetrics(-20.0, -1.0, -15.0)
    )
    monkeypatch.setattr(
        frames,
        "sample_frames",
        lambda path: np.full((3, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), 128, dtype=np.uint8),
    )


def test_metric_checks_run_every_integrity_guard_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A default profile runs only integrity checks and serializes their evidence."""
    _install_passing_metrics(monkeypatch)

    checks = metric_checks.metric_checks(_info(), _info(), QcProfile())

    assert {check.name for check in checks} == {
        "black_frames",
        "freeze",
        "flicker",
        "crop",
        "audio_level",
    }
    assert all(check.status in {"pass", "warn"} for check in checks)
    report = QcReport(passed=True, checks=tuple(checks), suspicious_timestamps=())
    payload = json.loads(report.model_dump_json())
    names = [check["name"] for check in payload["checks"]]
    assert names == ["black_frames", "freeze", "flicker", "crop", "audio_level"]


@pytest.mark.parametrize(
    "payload",
    [
        {"unknown_guard_threshold": 0.9},
        {"unknown_quality_scope": False},
        {"unknown_timeline_mode": "frame_index"},
        {"unknown_comparison_mode": "warn"},
    ],
)
def test_profile_rejects_unknown_retired_fields(payload: dict[str, object]) -> None:
    """Strict models reject old QC profile fields that are no longer declared."""
    with pytest.raises(ValidationError):
        QcProfile.model_validate(payload)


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
