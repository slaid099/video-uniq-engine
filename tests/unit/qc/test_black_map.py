"""Regression tests for time-map-aware black and edge checks."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import (
    FrameTimeline,
    QcExpectations,
    QcProfile,
)
from video_uniq_engine.schemas.result.models import Segment


def _info(*, path: str = "/tmp/output.mp4", duration: float = 2.0, fps: float = 30.0) -> MediaInfo:
    """Build media info with deterministic defaults."""
    return MediaInfo(
        path=Path(path),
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
    )


def _video(
    *,
    black: tuple[tuple[float, float], ...] = (),
) -> metrics.VideoMetrics:
    """Build measured video metrics without running FFmpeg."""
    return metrics.VideoMetrics(
        black=black,
        freeze=(),
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,), ydif=(1.0,)),
    )


def _profile(**overrides: object) -> QcProfile:
    """Build a QC profile with enabled expectations."""
    return QcProfile(expect=QcExpectations(), **overrides)


def _sampled(black_index: int, count: int = 3) -> NDArray[np.uint8]:
    """Return sampled frames with one full-black sample."""
    sampled = np.full((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), 128, dtype=np.uint8)
    sampled[black_index] = 0
    return sampled


def _ordinary(count: int = 3) -> NDArray[np.uint8]:
    """Return sampled frames without any solid defect."""
    return np.full((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), 128, dtype=np.uint8)


def test_unmapped_black_sample_is_not_a_new_black_defect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A black sample past the segment plan is a gap, not a defect."""
    monkeypatch.setattr(
        frames,
        "sample_frames",
        lambda path: _ordinary() if str(path).endswith("source.mp4") else _sampled(2),
    )
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((1.2, 1.4),)),
        _video(),
        _profile(temporal_mapping="segment_map"),
        (Segment(start=0.0, end=1.0, speed=1.0),),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0
    assert check.metrics["black_frame_frames"] == 0


def test_frame_repeat_maps_black_span_by_output_frames(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repeated source black span keeps the source frames it really shows."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=8,
        frame_map=(0, 0, 1, 1, 2, 2, 3, 3),
    )

    mapped = frames.map_output_interval_to_source(
        0.0,
        8 / 30,
        (),
        frame_timelines=(timeline,),
        output_fps=30.0,
    )

    assert mapped == pytest.approx((0.0, 4 / 30))
    monkeypatch.setattr(frames, "sample_frames", lambda path: _sampled(0))
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((0.0, 8 / 30),)),
        _video(black=((0.0, 4 / 30),)),
        _profile(frame_timelines=(timeline,)),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_collapsed_repeat_interval_keeps_a_mapped_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One black output frame on a repeated source frame is still a defect."""
    timeline = FrameTimeline(
        source_fps=10.0,
        output_fps=10.0,
        block=8,
        frame_map=(0, 0, 1, 1, 2, 2, 3, 3),
    )

    mapped = frames.map_output_interval_to_source(
        0.0,
        0.1,
        (),
        frame_timelines=(timeline,),
        output_fps=10.0,
    )

    assert mapped == pytest.approx((0.0, 0.1))
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(fps=10.0),
        _video(black=((0.0, 0.1),)),
        _video(),
        _profile(frame_timelines=(timeline,)),
    )

    assert check.status == "fail"
    assert check.metrics["unexpected_black_intervals"] == 1
