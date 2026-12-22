"""Unit tests for always-on integrity checks and their serialization."""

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
    """Install deterministic passing measurements for every integrity check."""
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
    """A default profile runs every integrity check and serializes its evidence."""
    _install_passing_metrics(monkeypatch)

    checks = metric_checks.metric_checks(_info(), _info(), QcProfile())

    assert {check.name for check in checks} == {
        "black_frames",
        "freeze",
        "flicker",
        "crop",
        "audio_level",
    }
    assert all(check.status == "pass" for check in checks)
    report = QcReport(passed=True, checks=tuple(checks), suspicious_timestamps=())
    payload = json.loads(report.model_dump_json())
    black = next(check for check in payload["checks"] if check["name"] == "black_frames")
    assert black["metrics"]["unexpected_black_intervals"] == 0
    audio = next(check for check in payload["checks"] if check["name"] == "audio_level")
    assert audio["metrics"]["peak_limit_dbfs"] == -0.1


@pytest.mark.parametrize(
    "overrides",
    [
        {"flicker_ydif": 0.0},
        {"flicker_fraction": -0.1},
        {"flicker_fraction": 1.1},
        {"flicker_source_ratio": 0.9},
        {"audio_silence_lufs": 1.0},
        {"audio_peak_dbfs": 0.5},
    ],
)
def test_profile_rejects_invalid_integrity_thresholds(overrides: dict[str, object]) -> None:
    """Integrity thresholds stay inside their documented safe bounds."""
    with pytest.raises(ValidationError):
        QcProfile(**overrides)  # type: ignore[arg-type]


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
