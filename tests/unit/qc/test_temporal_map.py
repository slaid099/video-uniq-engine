"""Regression tests for source-frame identification in temporal integrity checks."""

from __future__ import annotations

import pytest

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.qc.timeline_frames import frame_schedule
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


def test_mixed_segment_speeds_keep_exact_repeated_frames() -> None:
    """A VFR segment plan must not shift the repeat block's frame ordinals."""
    segments = (
        Segment(start=0.0, end=1.0, speed=0.9),
        Segment(start=1.0, end=2.0, speed=1.1),
    )
    timeline = FrameTimeline(
        source_fps=29.7,
        output_fps=29.7,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(ydif=(1.0,) * 60)

    check = metric_checks.flicker_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=29.7),
        segments,
        source_fps=30.0,
    )

    assert check.metrics["repeated_frames_ignored"] == 15


def test_mixed_segment_speeds_explain_a_repeated_freeze() -> None:
    """A repeat pair after a retimed segment stays a declared repeat."""
    segments = (
        Segment(start=0.0, end=1.0, speed=0.9),
        Segment(start=1.0, end=2.0, speed=1.1),
    )
    timeline = FrameTimeline(
        source_fps=29.7,
        output_fps=29.7,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((4 / 27, 6 / 27),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=29.7),
        segments,
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert check.metrics["unexplained_freeze_intervals"] == 0


def test_mixed_segment_speeds_keep_a_real_freeze() -> None:
    """A frozen run across distinct source frames still fails in a VFR plan."""
    segments = (
        Segment(start=0.0, end=1.0, speed=0.9),
        Segment(start=1.0, end=2.0, speed=1.1),
    )
    timeline = FrameTimeline(
        source_fps=29.7,
        output_fps=29.7,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((4 / 27, 7 / 27),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=29.7),
        segments,
        source_fps=30.0,
    )

    assert check.status == "fail"


def test_rounded_freeze_end_does_not_include_the_next_frame() -> None:
    """FFmpeg's six-decimal freeze end at 0.066667 still names frame two."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((0.0, 0.066667),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "pass"


def test_rounded_freeze_start_does_not_include_the_previous_frame() -> None:
    """A repeat pair starting at 0.133333 excludes the distinct frame before it."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((0.133333, 0.2),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "pass"


def test_rounded_freeze_spanning_a_distinct_frame_still_fails() -> None:
    """Rounding the start must not hide a freeze that leaves the repeat pair."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((0.133333, 0.233334),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "fail"


def test_speed_timeline_maps_freeze_times_before_judging() -> None:
    """A 2x speed plan maps a frozen output run to distinct source frames."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=60.0)
    video = _video(freeze=((20 / 60, 22 / 60),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=60.0),
        source_fps=30.0,
    )

    assert check.status == "fail"
    assert check.metrics["unexplained_freeze_intervals"] == 1


def test_speed_plus_repeat_explains_a_repeated_freeze() -> None:
    """A speed map chained with a repeat map still names the repeated source frame."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=60.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((0.0, 2 / 60),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=60.0),
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert check.metrics["unexplained_freeze_intervals"] == 0


def test_speed_plus_repeat_ignores_repeated_pairs_in_flicker() -> None:
    """Repeat zeros disappear before the flicker guards under a speed map."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=60.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(ydif=(20.0, 0.0, 20.0, 20.0, 20.0, 0.0, 20.0, 20.0, 20.0, 0.0, 20.0, 20.0))

    check = metric_checks.flicker_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=60.0),
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert check.metrics["repeated_frames_ignored"] == 3


def test_speed_timeline_keeps_a_real_flicker() -> None:
    """A real brightness alternation still fails after a speed retime."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=60.0)
    video = _video(ydif=(20.0, 1.0, 20.0, 1.0, 20.0, 1.0, 20.0, 1.0))

    check = metric_checks.flicker_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=60.0),
        source_fps=30.0,
    )

    assert check.status == "fail"
    assert check.metrics["repeated_frames_ignored"] == 0


def test_speed_timeline_keeps_a_clean_render_passing() -> None:
    """A clean retimed render raises neither a freeze nor a flicker defect."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=60.0)
    video = _video(ydif=(1.0,) * 8)

    freeze = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=60.0),
        source_fps=30.0,
    )
    flicker = metric_checks.flicker_check(
        video,
        _source_stats(),
        _profile(timeline, expected_fps=60.0),
        source_fps=30.0,
    )

    assert freeze.status == "pass"
    assert flicker.status == "pass"


def test_segment_speed_only_keeps_a_real_freeze() -> None:
    """A widened segment plan keeps a real frozen run as a defect."""
    segments = (
        Segment(start=0.0, end=1.0, speed=0.90),
        Segment(start=1.0, end=2.0, speed=1.10),
    )
    video = _video(freeze=((4 / 27, 7 / 27),))

    check = metric_checks.freeze_check(
        video,
        _source_stats(),
        _profile(expected_fps=30.0),
        segments,
        source_fps=30.0,
    )

    assert check.status == "fail"
    assert check.metrics["unexplained_freeze_intervals"] == 1


def test_segment_speed_only_keeps_a_real_flicker() -> None:
    """A widened segment plan does not hide a real brightness alternation."""
    segments = (
        Segment(start=0.0, end=1.0, speed=0.90),
        Segment(start=1.0, end=2.0, speed=1.10),
    )
    video = _video(ydif=(20.0, 1.0, 20.0, 1.0, 20.0, 1.0, 20.0, 1.0))

    check = metric_checks.flicker_check(
        video,
        _source_stats(),
        _profile(expected_fps=30.0),
        segments,
        source_fps=30.0,
    )

    assert check.status == "fail"
    assert check.metrics["repeated_frames_ignored"] == 0


def test_frame_schedule_names_the_skipped_source_frames() -> None:
    """A repeat map that drops tail frames jumps to the next block's first frame."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=30.0, block=5, frame_map=(0, 1, 1, 2, 2))

    schedule = frame_schedule((timeline,), (), 30.0, 10)

    assert schedule is not None
    times, ids = schedule
    assert ids[:10] == [0, 1, 1, 2, 2, 5, 6, 6, 7, 7]
    assert times[:10] == [pytest.approx(index / 30) for index in range(10)]


def test_block_jump_explained_by_the_source_is_not_flicker() -> None:
    """A boundary difference that spans source frames the source moved through is motion."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=30.0, block=5, frame_map=(0, 1, 1, 2, 2))
    video = _video(ydif=(0.0, 0.0, 0.0, 0.0, 0.0, 20.0, 0.0, 0.0, 0.0, 0.0))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(12.0,) * 12)

    check = metric_checks.flicker_check(
        video,
        source_stats,
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert check.metrics["repeated_frames_ignored"] == 4


def test_block_jump_the_source_does_not_explain_is_flicker() -> None:
    """The same block jump on a still source stays an unexplained difference."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=30.0, block=5, frame_map=(0, 1, 1, 2, 2))
    video = _video(ydif=(0.0, 0.0, 0.0, 0.0, 0.0, 20.0, 0.0, 0.0, 0.0, 0.0))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(1.0,) * 12)

    check = metric_checks.flicker_check(
        video,
        source_stats,
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "fail"
    assert check.metrics["repeated_frames_ignored"] == 4


def test_block_jump_past_the_source_statistics_is_not_flicker() -> None:
    """A mapped span the source statistics do not cover is not judged and does not fail."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=30.0, block=5, frame_map=(0, 1, 1, 2, 2))
    video = _video(ydif=(0.0, 0.0, 0.0, 0.0, 0.0, 20.0, 0.0, 0.0, 0.0, 0.0))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(1.0, 1.0, 1.0))

    check = metric_checks.flicker_check(
        video,
        source_stats,
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert check.metrics["repeated_frames_ignored"] == 4


@pytest.mark.parametrize(
    "frame_map",
    [(0, 0, 1, 2, 3), (0, 1, 1, 2, 3), (0, 1, 2, 3, 3)],
)
def test_repeats_at_each_block_position_are_counted(
    frame_map: tuple[int, ...],
) -> None:
    """A repeat at the block start, middle or end stays a declared repeat."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=30.0, block=5, frame_map=frame_map)
    video = _video(ydif=(0.0,) * 10)
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(10.0,) * 12)

    check = metric_checks.flicker_check(
        video,
        source_stats,
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert check.metrics["repeated_frames_ignored"] == 2


def test_consecutive_repeats_inside_a_block_are_counted() -> None:
    """Several repeated frames in one block are repeats, not an unexplained freeze."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=30.0, block=4, frame_map=(0, 0, 0, 1))
    video = _video(ydif=(0.0,) * 12)
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(10.0,) * 14)

    check = metric_checks.flicker_check(
        video,
        source_stats,
        _profile(timeline, expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert check.metrics["repeated_frames_ignored"] == 6
