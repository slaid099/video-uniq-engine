"""Exact segment-grid mapping and rounded PTS regressions for QC time maps."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import build_profile
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import FrameTimeline, QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import Segment

_SOURCE_FPS = 30.0


def _source() -> MediaInfo:
    """Build a 120-frame, 30 fps source description for planning."""
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=4.0,
        width=320,
        height=240,
        fps=_SOURCE_FPS,
        nominal_fps=_SOURCE_FPS,
        video_duration=4.0,
        audio_duration=4.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )


def _segments() -> tuple[Segment, ...]:
    """Return two frame-aligned segments with different speeds."""
    return (
        Segment(start=0.0, end=1.0, speed=1.0),
        Segment(start=1.0, end=2.0, speed=0.5),
    )


def _segment_time(index: int) -> float:
    """Return the segment-output PTS of one 30 fps source frame."""
    if index < 30:
        return index / _SOURCE_FPS
    return 1.0 + (index - 30) / (_SOURCE_FPS * 0.5)


def _plan_frame_time(segments: Sequence[Segment], index: int) -> float:
    """Return the segment-output PTS of one source frame for planned segments."""
    offset = 0.0
    for segment in segments:
        base = round(segment.start * _SOURCE_FPS)
        count = round((segment.end - segment.start) * _SOURCE_FPS)
        if base <= index < base + count:
            return offset + (index - base) / (_SOURCE_FPS * segment.speed)
        offset += count / (_SOURCE_FPS * segment.speed)
    raise AssertionError(f"frame {index} outside segment map")


def test_rounded_speed_pts_snaps_to_the_frame_boundary() -> None:
    """Six-decimal PTS at 1.04x speed stays on its frame, not one frame early."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=31.2)

    assert timeline.map_time(0.160256) == pytest.approx(5 / 30)
    mapped = frames.map_output_time_to_source(0.160256, [], frame_timelines=(timeline,))
    assert mapped == pytest.approx(5 / 30)


def test_rounded_speed_pts_do_not_report_false_flicker() -> None:
    """A rounded PTS grid must map every frame to itself, not flicker."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=31.2)
    pts = tuple(round(index / 31.2, 6) for index in range(30))
    ydif = tuple(0.0 if index % 2 == 0 else 20.0 for index in range(30))
    video = metrics.VideoMetrics(
        black=(),
        freeze=(),
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,) * 30, ydif=ydif, pts=pts),
    )
    source_stats = metrics.SignalStats(yavg=(100.0,) * 30, ydif=ydif)
    profile = QcProfile(
        expect=QcExpectations(),
        frame_timelines=(timeline,),
        expected_fps=31.2,
    )

    check = metric_checks.flicker_check(
        video,
        source_stats,
        profile,
        source_fps=30.0,
        output_fps=31.2,
    )

    assert check.status == "pass"


def test_segment_grid_timeline_requires_and_rejects_grid_fps() -> None:
    """Only a segment grid may declare the frame rate of its input grid."""
    with pytest.raises(ValueError):
        FrameTimeline(source_fps=30.0, output_fps=30.0, input_grid="segment")
    with pytest.raises(ValueError):
        FrameTimeline(source_fps=30.0, output_fps=30.0, grid_fps=30.0)
    with pytest.raises(ValueError):
        FrameTimeline(source_fps=30.0, output_fps=30.0, grid_time_base=1 / 15360)


def test_segment_grid_quantized_pts_snap_by_input_time_base() -> None:
    """A PTS truncated by the input time base stays on its frame boundary."""
    segments = (Segment(start=0.0, end=1.0, speed=1.0), Segment(start=1.0, end=2.0, speed=1.0))
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        input_grid="segment",
        grid_fps=30.0,
        grid_time_base=1 / 15360,
    )
    quantized = 1.0 + (1.0 - 0.003) / 30.0

    mapped = frames.map_output_time_to_source(quantized, segments, frame_timelines=(timeline,))

    assert mapped == pytest.approx(31 / 30.0, abs=1e-6)


def test_mixed_segment_speed_maps_frame_repeat_on_exact_pts() -> None:
    """A repeat after mixed segment speeds maps through real segment PTS."""
    segments = _segments()
    timeline = FrameTimeline(
        source_fps=20.0,
        output_fps=20.0,
        block=4,
        frame_map=(0, 1, 1, 2),
        input_grid="segment",
        grid_fps=30.0,
    )

    for slot in (0, 5, 29, 30, 31, 40, 59):
        pts = round(_segment_time(slot), 6)
        mapped = frames.map_output_time_to_source(pts, segments, frame_timelines=(timeline,))
        block = (slot // 4) * 4 + timeline.frame_map[slot % 4]
        assert mapped == pytest.approx(block / 30.0, abs=1e-6)


def test_mixed_segment_speed_maps_speed_stage_on_exact_pts() -> None:
    """A speed stage after mixed segments scales their exact PTS grid."""
    segments = _segments()
    timeline = FrameTimeline(
        source_fps=20.0,
        output_fps=25.0,
        input_grid="segment",
        grid_fps=30.0,
    )

    for slot in (0, 1, 29, 30, 45, 59):
        pts = round(_segment_time(slot) / 1.25, 6)
        mapped = frames.map_output_time_to_source(pts, segments, frame_timelines=(timeline,))
        assert mapped == pytest.approx(slot / 30.0, abs=1e-6)


def test_chained_segment_grid_timelines_compose_drop_first_shifts() -> None:
    """Two downstream segment-grid timelines compose their drop shifts."""
    segments = _segments()
    first = FrameTimeline(
        source_fps=20.0,
        output_fps=20.0,
        drop_first=True,
        input_grid="segment",
        grid_fps=30.0,
    )
    second = FrameTimeline(
        source_fps=20.0,
        output_fps=25.0,
        drop_first=True,
        block=4,
        frame_map=(0, 1, 1, 2),
        input_grid="segment",
        grid_fps=30.0,
    )

    for slot in (0, 4, 29, 30, 55):
        pts = round(_segment_time(slot + 2) / 1.25, 6)
        mapped = frames.map_output_time_to_source(pts, segments, frame_timelines=(first, second))
        block = (slot // 4) * 4 + second.frame_map[slot % 4]
        assert mapped == pytest.approx((block + 2) / 30.0, abs=1e-6)


def test_planned_segment_speed_with_frame_repeat_uses_segment_grid() -> None:
    """Planning wires mixed segments and a later repeat to the segment grid."""
    profile = build_profile(
        "test/segment-repeat",
        (
            ProfileEffect(
                name="segment_speed",
                params={
                    "intensity_min": 0.04,
                    "intensity_max": 0.08,
                    "factor_min": 0.90,
                    "factor_max": 1.10,
                },
            ),
            ProfileEffect(
                name="frame_repeat",
                params={
                    "frame_repeat_probability_min": 1.0,
                    "frame_repeat_probability_max": 1.0,
                },
            ),
        ),
    )
    plan = plan_profile(_source(), profile, 0, "8.0.0")
    timeline = plan.qc_profile.frame_timelines[0]
    count = plan.qc_profile.expected_frame_count or 0

    assert plan.segments
    assert len({round(segment.speed, 6) for segment in plan.segments}) > 1
    assert timeline.input_grid == "segment"
    assert timeline.grid_fps == _SOURCE_FPS
    assert timeline.block > 0
    assert count > 0
    for slot in range(count):
        pts = round(_plan_frame_time(plan.segments, slot), 6)
        mapped = frames.map_output_time_to_source(
            pts,
            plan.segments,
            frame_timelines=plan.qc_profile.frame_timelines,
        )
        block = (slot // timeline.block) * timeline.block
        block += timeline.frame_map[slot % timeline.block]
        assert mapped == pytest.approx(block / _SOURCE_FPS, abs=1e-6)


def test_planned_segment_speed_with_speed_uses_segment_grid() -> None:
    """Planning wires mixed segments and a later speed stage to the segment grid."""
    profile = build_profile(
        "test/segment-speed",
        (
            ProfileEffect(
                name="segment_speed",
                params={
                    "intensity_min": 0.04,
                    "intensity_max": 0.08,
                    "factor_min": 0.90,
                    "factor_max": 1.10,
                },
            ),
            ProfileEffect(name="speed", params={"speed_min": 1.25, "speed_max": 1.25}),
        ),
    )
    plan = plan_profile(_source(), profile, 0, "8.0.0")
    timeline = plan.qc_profile.frame_timelines[0]
    count = plan.qc_profile.expected_frame_count or 0

    assert plan.segments
    assert timeline.input_grid == "segment"
    assert timeline.grid_fps == _SOURCE_FPS
    assert timeline.output_fps / timeline.source_fps == pytest.approx(1.25)
    assert count > 0
    for slot in range(count):
        pts = round(_plan_frame_time(plan.segments, slot) / 1.25, 6)
        mapped = frames.map_output_time_to_source(
            pts,
            plan.segments,
            frame_timelines=plan.qc_profile.frame_timelines,
        )
        assert mapped == pytest.approx(slot / _SOURCE_FPS, abs=1e-6)
