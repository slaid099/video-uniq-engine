"""Regression tests for source-frame identification in temporal integrity checks."""

from __future__ import annotations

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.schemas.qc.models import FrameTimeline, QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import Segment


def _video(
    *,
    freeze: tuple[tuple[float, float | None], ...] = (),
    ydif: tuple[float, ...] = (1.0, 1.0, 1.0),
) -> metrics.VideoMetrics:
    """Build measured video metrics without running FFmpeg."""
    return metrics.VideoMetrics(
        black=(),
        freeze=freeze,
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,) * len(ydif), ydif=ydif),
    )


def _profile(*timelines: FrameTimeline, expected_fps: float) -> QcProfile:
    """Build a profile carrying exact frame maps at one output rate."""
    return QcProfile(
        expect=QcExpectations(),
        expected_fps=expected_fps,
        frame_timelines=timelines,
    )


def _source_stats() -> metrics.SignalStats:
    """Build moving-source luma statistics."""
    return metrics.SignalStats(yavg=(10.0,), ydif=(20.0, 20.0, 20.0))


def test_mixed_segment_speed_uses_the_original_source_frame_rate() -> None:
    """A post-segment timeline rate must not merge distinct source frames."""
    segments = (Segment(start=0.0, end=2.0, speed=0.9),)
    timeline = FrameTimeline(
        source_fps=27.0,
        output_fps=27.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(ydif=(0.0, 20.0, 20.0, 20.0, 0.0, 20.0))

    check = metric_checks.flicker_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=27.0),
        segments,
        source_fps=30.0,
    )

    assert check.metrics["repeated_frames_ignored"] == 2


def test_repeat_freeze_at_a_non_zero_block_start_is_explained() -> None:
    """Freeze start names the first repeated frame, not the frame before it."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((4 / 30, 6 / 30),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert check.metrics["unexplained_freeze_intervals"] == 0


def test_first_block_repeat_freeze_is_explained() -> None:
    """A repeated pair at the start of the timeline is also a declared repeat."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((0.0, 2 / 30),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "pass"


def test_freeze_across_distinct_source_frames_still_fails() -> None:
    """A frozen run that leaves the repeated pair remains a real defect."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((4 / 30, 7 / 30),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "fail"


def test_mixed_segment_speed_keeps_real_frame_differences() -> None:
    """Only the actual repeated frame is dropped from the flicker basis."""
    segments = (Segment(start=0.0, end=2.0, speed=0.9),)
    timeline = FrameTimeline(
        source_fps=27.0,
        output_fps=27.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(ydif=(0.0, 0.0, 20.0, 0.0, 0.0, 0.0))

    check = metric_checks.flicker_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=27.0),
        segments,
        source_fps=30.0,
    )

    assert check.status == "fail"
    assert check.metrics["repeated_frames_ignored"] == 2


def test_identity_timeline_uses_the_original_rate_as_well() -> None:
    """Without a segment map the probed source rate still names frames."""
    timeline = FrameTimeline(
        source_fps=frames.SAMPLE_FPS,
        output_fps=frames.SAMPLE_FPS,
        block=2,
        frame_map=(0, 0),
    )
    video = _video(ydif=(20.0, 0.0, 20.0, 0.0, 20.0, 0.0))

    check = metric_checks.flicker_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=frames.SAMPLE_FPS),
        source_fps=frames.SAMPLE_FPS,
    )

    assert check.metrics["repeated_frames_ignored"] == 3
