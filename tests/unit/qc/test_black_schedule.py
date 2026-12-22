"""Regression tests for schedule-aware black and edge checks."""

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
    SolidWindow,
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


def test_inserted_window_is_checked_before_the_repeat_map(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An inserted clip shifts output time but not the repeated source span."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 1),
    )
    window = SolidWindow(start=1.0, end=1.15)

    mapped = frames.map_output_interval_to_source(
        2.15,
        2.65,
        (),
        frame_timelines=(timeline,),
        inserted_windows=(window,),
        output_fps=30.0,
        source_fps=30.0,
    )

    assert mapped == pytest.approx((1.983333, 2.45), abs=1e-6)
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((2.15, 2.65),)),
        _video(black=((1.983333, 2.45),)),
        _profile(frame_timelines=(timeline,), intentional_solid_windows=(window,)),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_inserted_window_frame_overhang_is_not_a_new_black() -> None:
    """A detector interval ending at the next frame start stays inserted."""
    window = SolidWindow(start=1.0, end=1.15)

    mapped = frames.map_output_interval_to_source(
        1.0,
        1.166667,
        (),
        inserted_windows=(window,),
        output_fps=30.0,
        source_fps=30.0,
    )

    assert mapped is None


def test_slowed_timeline_black_past_the_segment_total_is_a_defect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A frame map may stretch the plan past the raw segment duration."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=15.0)
    segments = (Segment(start=0.0, end=1.0, speed=1.0),)

    mapped = frames.map_output_interval_to_source(
        1.2,
        1.4,
        segments,
        frame_timelines=(timeline,),
        output_fps=15.0,
        source_fps=30.0,
    )

    assert mapped == pytest.approx((0.6, 0.7))
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((1.2, 1.4),)),
        _video(),
        _profile(temporal_mapping="segment_map", frame_timelines=(timeline,)),
        segments,
    )

    assert check.status == "fail"
    assert check.metrics["unexpected_black_intervals"] == 1


@pytest.mark.parametrize("fps", [10.0, 30.0])
def test_black_on_a_non_black_source_frame_is_a_defect(
    monkeypatch: pytest.MonkeyPatch,
    fps: float,
) -> None:
    """The mapped span includes the whole last black source frame."""
    segments = (Segment(start=0.0, end=2.0, speed=1.0),)
    source_end = 0.2
    output_end = source_end + 1 / fps

    mapped = frames.map_output_interval_to_source(
        0.0,
        output_end,
        segments,
        output_fps=fps,
        source_fps=fps,
    )

    assert mapped == pytest.approx((0.0, output_end))
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4", fps=fps),
        _info(fps=fps),
        _video(black=((0.0, output_end),)),
        _video(black=((0.0, source_end),)),
        _profile(temporal_mapping="segment_map"),
        segments,
    )

    assert check.status == "fail"
    assert check.metrics["unexpected_black_intervals"] == 1


def test_retimed_inserted_black_interval_and_sample_are_gaps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A flash inserted before the speed stage has no source frame."""
    segments = (Segment(start=0.0, end=2.0, speed=0.5),)
    window = SolidWindow(start=0.5, end=0.7)
    profile = _profile(
        temporal_mapping="segment_map",
        intentional_solid_windows=(window,),
    )

    assert (
        frames.map_output_interval_to_source(
            1.0,
            1.4,
            segments,
            inserted_windows=(window,),
            output_fps=30.0,
            source_fps=30.0,
        )
        is None
    )
    assert (
        frames.map_output_sample_to_source(
            1.25,
            segments,
            inserted_windows=(window,),
            output_fps=30.0,
            source_fps=30.0,
        )
        is None
    )
    monkeypatch.setattr(frames, "sample_frames", lambda path: _sampled(2, count=4))
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((1.0, 1.4),)),
        _video(),
        profile,
        segments,
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0
    assert check.metrics["black_frame_frames"] == 0


def test_retimed_real_black_outside_the_inserted_window_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A black span next to an inserted flash keeps its mapped source frame."""
    segments = (Segment(start=0.0, end=2.0, speed=0.5),)
    window = SolidWindow(start=0.5, end=0.7)
    profile = _profile(
        temporal_mapping="segment_map",
        intentional_solid_windows=(window,),
    )

    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((2.0, 2.4),)),
        _video(),
        profile,
        segments,
    )

    assert check.status == "fail"
    assert check.metrics["unexpected_black_intervals"] == 1


def test_mixed_segment_speeds_use_the_exact_source_frame_schedule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repeated frame after mixed speeds maps by its original source frame."""
    timeline = FrameTimeline(
        source_fps=29.7,
        output_fps=29.7,
        block=4,
        frame_map=(0, 0, 1, 1),
    )
    segments = (
        Segment(start=0.0, end=1.0, speed=0.9),
        Segment(start=1.0, end=2.0, speed=1.1),
    )

    mapped = frames.map_output_interval_to_source(
        1.037037,
        1.171717,
        segments,
        frame_timelines=(timeline,),
        output_fps=30.0,
        source_fps=30.0,
    )

    assert mapped == pytest.approx((28 / 30, 1.0))
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((1.037037, 1.171717),)),
        _video(black=((28 / 30, 1.0),)),
        _profile(temporal_mapping="segment_map", frame_timelines=(timeline,)),
        segments,
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0
