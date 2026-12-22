"""Integrity checks on trimmed, retimed and scene-changing timelines."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.qc import frames, metric_checks, metrics, uniform
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import (
    FrameTimeline,
    QcExpectations,
    QcProfile,
    SolidWindow,
)
from video_uniq_engine.schemas.result.models import Segment


def _info(*, path: str = "/tmp/output.mp4", duration: float = 2.0) -> MediaInfo:
    """Build media info with deterministic defaults."""
    return MediaInfo(
        path=Path(path),
        duration=duration,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=duration,
        audio_duration=duration,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )


def _video(
    *,
    black: tuple[tuple[float, float], ...] = (),
    freeze: tuple[tuple[float, float | None], ...] = (),
    ydif: tuple[float, ...] = (1.0, 1.0, 1.0),
    pts: tuple[float, ...] = (),
) -> metrics.VideoMetrics:
    """Build measured video metrics without running FFmpeg."""
    return metrics.VideoMetrics(
        black=black,
        freeze=freeze,
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(
            yavg=(100.0,) * len(ydif),
            ydif=ydif,
            pts=pts,
        ),
    )


def _profile(**overrides: object) -> QcProfile:
    """Build a QC profile with enabled expectations."""
    return QcProfile(expect=QcExpectations(), **overrides)


def _ordinary_frames(count: int = 3) -> NDArray[np.uint8]:
    """Return sampled frames that contain no black edge or corner."""
    return np.full((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), 128, dtype=np.uint8)


def test_trimmed_source_black_interval_is_inherited(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A black scene shifted by the trim still belongs to the source."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(duration=1.85),
        _video(black=((0.35, 0.85),)),
        _video(black=((0.5, 1.0),)),
        _profile(source_start=0.15, expected_duration=1.85),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_segment_map_black_interval_is_inherited(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A retimed black scene is checked in source time, not output time."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((0.2, 0.4),)),
        _video(black=((0.1, 0.2),)),
        _profile(temporal_mapping="segment_map"),
        (Segment(start=0.0, end=1.0, speed=0.5),),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_source_scene_change_does_not_mask_sustained_flicker() -> None:
    """One large source change is not a baseline that hides output flicker."""
    video = _video(ydif=(20.0, 0.0, 20.0, 0.0, 20.0))
    source_stats = metrics.SignalStats(
        yavg=(10.0,),
        ydif=(0.5, 30.0, 0.5, 0.5, 0.5),
    )

    check = metric_checks.flicker_check(video, source_stats, _profile())

    assert check.status == "fail"


def test_jump_cut_black_interval_maps_through_the_segment_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cut before a source black scene keeps its shifted output explained."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4", duration=6.0),
        _info(duration=5.85),
        _video(black=((1.85, 2.35),)),
        _video(black=((2.0, 2.5),)),
        _profile(
            temporal_mapping="segment_map",
            expected_duration=5.85,
        ),
        (Segment(start=0.0, end=1.0, speed=1.0), Segment(start=1.15, end=6.0, speed=1.0)),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_black_interval_spanning_jump_cut_inherits_both_source_scenes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cut that joins two source black scenes keeps both halves inherited."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4", duration=6.0),
        _info(duration=5.8),
        _video(black=((0.8, 1.2),)),
        _video(black=((0.8, 1.0), (1.2, 1.4))),
        _profile(
            temporal_mapping="segment_map",
            expected_duration=5.8,
        ),
        (Segment(start=0.0, end=1.0, speed=1.0), Segment(start=1.2, end=6.0, speed=1.0)),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_black_flash_black_interval_skips_the_inserted_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An inserted black clip shifts an inherited scene without hiding it."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4", duration=6.0),
        _info(duration=6.15),
        _video(black=((2.15, 2.65),)),
        _video(black=((2.0, 2.5),)),
        _profile(
            expected_duration=6.15,
            intentional_solid_windows=(SolidWindow(start=1.0, end=1.15),),
        ),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_unmapped_duration_change_gap_is_not_a_new_black_defect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unmapped interval has no source frame; integrity does not fail on it."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4", duration=6.0),
        _info(duration=5.8),
        _video(black=((1.8, 2.2),)),
        _video(black=((2.0, 2.4),)),
        _profile(expected_duration=5.8),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_black_interval_on_a_mapped_source_frame_still_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A mapped black interval absent from the source remains a defect."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4", duration=6.0),
        _info(duration=5.85),
        _video(black=((1.85, 2.35),)),
        _video(black=()),
        _profile(
            temporal_mapping="segment_map",
            expected_duration=5.85,
        ),
        (Segment(start=0.0, end=1.0, speed=1.0), Segment(start=1.15, end=6.0, speed=1.0)),
    )

    assert check.status == "fail"
    assert check.metrics["unexpected_black_intervals"] == 1


def test_freeze_is_legitimate_for_a_declared_repeat_window() -> None:
    """A repeated source frame maps a freeze interval onto one source frame."""
    repeat = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=30,
        frame_map=(0,) * 30,
    )
    profile = _profile(frame_timelines=(repeat,), expected_fps=30.0)
    video = _video(freeze=((0.0, 0.5),), ydif=(5.0,) * 15)
    source_stats = metrics.SignalStats(yavg=(10.0,) * 15, ydif=(5.0,) * 15)

    check = metric_checks.freeze_check(
        video,
        source_stats,
        profile,
        source_fps=30.0,
        output_fps=30.0,
    )

    assert check.status == "pass"


def test_freeze_on_a_mapped_moving_span_still_fails() -> None:
    """A freeze over many mapped source frames remains a real defect."""
    profile = _profile(
        temporal_mapping="segment_map",
        expected_fps=30.0,
    )
    video = _video(freeze=((0.0, 0.5),), ydif=(5.0,) * 15)
    source_stats = metrics.SignalStats(yavg=(10.0,) * 15, ydif=(5.0,) * 15)

    check = metric_checks.freeze_check(
        video,
        source_stats,
        profile,
        segments=(Segment(start=0.0, end=2.0, speed=1.0),),
        source_fps=30.0,
        output_fps=30.0,
    )

    assert check.status == "fail"


def test_flicker_accounts_for_planned_frame_repeats() -> None:
    """Repeated frames have an expected zero luma change on the output grid."""
    repeat = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    profile = _profile(frame_timelines=(repeat,), expected_fps=30.0)
    observed = (0.0, 0.0, 20.0, 20.0, 0.0, 0.0, 20.0, 20.0)
    video = _video(ydif=observed)
    source_stats = metrics.SignalStats(yavg=(100.0,) * 10, ydif=(0.0, 20.0, 20.0, 20.0) * 2)

    check = metric_checks.flicker_check(
        video,
        source_stats,
        profile,
        source_fps=30.0,
        output_fps=30.0,
    )

    assert check.status == "pass"


def test_flicker_accounts_for_speed_retiming() -> None:
    """A speed-scaled timeline uses mapped source differences, not raw time."""
    speed = FrameTimeline(source_fps=30.0, output_fps=60.0)
    profile = _profile(frame_timelines=(speed,), expected_fps=60.0)
    observed = (0.0, 20.0, 20.0, 20.0)
    video = _video(ydif=observed)
    source_stats = metrics.SignalStats(yavg=(100.0,) * 4, ydif=(0.0, 20.0, 20.0, 20.0))

    check = metric_checks.flicker_check(
        video,
        source_stats,
        profile,
        source_fps=30.0,
        output_fps=60.0,
    )

    assert check.status == "pass"


def test_flicker_fails_on_mixed_speed_vfr_output() -> None:
    """Actual PTS map mixed-speed frames; average fps would mirror flicker."""
    segments = (
        Segment(start=0.0, end=2.0, speed=2.0),
        Segment(start=2.0, end=4.0, speed=0.5),
    )
    profile = _profile(temporal_mapping="segment_map", expected_fps=0.8)
    video = _video(
        ydif=(0.0, 20.0, 0.0, 20.0),
        pts=(0.0, 0.5, 1.0, 3.0),
    )
    source_stats = metrics.SignalStats(
        yavg=(100.0,) * 4,
        ydif=(0.0, 1.0, 1.0, 20.0),
    )

    check = metric_checks.flicker_check(
        video,
        source_stats,
        profile,
        segments=segments,
        source_fps=1.0,
        output_fps=0.8,
    )

    assert check.status == "fail"


def test_freeze_fails_over_moving_source_with_mixed_speed_segments() -> None:
    """A freeze in a VFR segment maps to several moving source frames."""
    segments = (
        Segment(start=0.0, end=1.0, speed=2.0),
        Segment(start=1.0, end=2.0, speed=0.5),
    )
    profile = _profile(temporal_mapping="segment_map", expected_fps=10.0)
    video = _video(freeze=((0.5, 1.0),), ydif=(5.0,) * 10)
    source_stats = metrics.SignalStats(yavg=(10.0,) * 20, ydif=(5.0,) * 20)

    check = metric_checks.freeze_check(
        video,
        source_stats,
        profile,
        segments=segments,
        source_fps=10.0,
        output_fps=10.0,
    )

    assert check.status == "fail"


def test_freeze_inside_a_slow_segment_frame_is_planned() -> None:
    """A short output freeze on a slowed span maps to one source frame step."""
    segments = (Segment(start=0.0, end=2.0, speed=0.5),)
    profile = _profile(temporal_mapping="segment_map", expected_fps=1.0)
    video = _video(freeze=((0.0, 1.0),), ydif=(5.0,) * 4)
    source_stats = metrics.SignalStats(yavg=(10.0,) * 4, ydif=(5.0,) * 4)

    check = metric_checks.freeze_check(
        video,
        source_stats,
        profile,
        segments=segments,
        source_fps=2.0,
        output_fps=1.0,
    )

    assert check.status == "pass"


def test_freeze_maps_through_segment_speed_and_frame_timeline() -> None:
    """Combined maps invert downstream repeats before applying segment speeds."""
    repeat = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=30,
        frame_map=(0,) * 30,
    )
    segments = (
        Segment(start=0.0, end=1.0, speed=1.0),
        Segment(start=1.0, end=2.0, speed=2.0),
    )
    profile = _profile(
        temporal_mapping="segment_map",
        frame_timelines=(repeat,),
        expected_fps=30.0,
    )
    source_stats = metrics.SignalStats(yavg=(10.0,) * 60, ydif=(5.0,) * 60)

    planned = metric_checks.freeze_check(
        _video(freeze=((0.0, 0.5),), ydif=(5.0,) * 15),
        source_stats,
        profile,
        segments=segments,
        source_fps=30.0,
        output_fps=30.0,
    )
    unplanned = metric_checks.freeze_check(
        _video(freeze=((0.5, 1.1),), ydif=(5.0,) * 33),
        source_stats,
        profile,
        segments=segments,
        source_fps=30.0,
        output_fps=30.0,
    )

    assert planned.status == "pass"
    assert unplanned.status == "fail"


def test_black_flash_window_maps_through_speed_stage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A declared prepass flash shifted by speed stays ignored, real black fails."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    speed = FrameTimeline(source_fps=30.0, output_fps=60.0)
    profile = _profile(
        frame_timelines=(speed,),
        expected_duration=3.075,
        intentional_solid_windows=(SolidWindow(start=1.0, end=1.15),),
    )
    source = _info(path="/tmp/source.mp4", duration=6.0)
    output = _info(duration=3.075)

    declared = metric_checks.black_check(
        source,
        output,
        _video(black=((0.5, 0.575),)),
        _video(black=()),
        profile,
    )
    outside = metric_checks.black_check(
        source,
        output,
        _video(black=((1.5, 1.7),)),
        _video(black=()),
        profile,
    )

    assert declared.status == "pass"
    assert declared.metrics["unexpected_black_intervals"] == 0
    assert outside.status == "fail"
    assert outside.metrics["unexpected_black_intervals"] == 1


def test_black_flash_window_masks_sampled_black_after_speed_retiming(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The edge scan compares output sample times with prepass-time windows."""
    speed = FrameTimeline(source_fps=30.0, output_fps=60.0)
    ordinary = _ordinary_frames(3)
    with_flash = ordinary.copy()
    with_flash[1] = 0

    def sample(path: Path) -> NDArray[np.uint8]:
        return with_flash if path == Path("/tmp/output.mp4") else ordinary

    monkeypatch.setattr(frames, "sample_frames", sample)
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4", duration=6.0),
        _info(duration=3.075),
        _video(),
        _video(),
        _profile(
            frame_timelines=(speed,),
            expected_duration=3.075,
            intentional_solid_windows=(SolidWindow(start=1.4, end=1.6),),
        ),
    )

    assert check.status == "pass"
    assert check.metrics["black_frame_frames"] == 0


def test_black_flash_window_masks_solid_run_after_speed_retiming(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Uniform-frame masking maps sampled output times back to the pre-pass."""
    speed = FrameTimeline(source_fps=30.0, output_fps=60.0)
    source_frames = _ordinary_frames(12)
    with_flash = _ordinary_frames(4)
    with_flash[1] = 0
    with_flash[2] = 0

    def sample(path: Path) -> NDArray[np.uint8]:
        return with_flash if path == Path("/tmp/output.mp4") else source_frames

    monkeypatch.setattr(frames, "sample_frames", sample)
    check, timestamps = uniform.uniform_frame_check(
        _info(path="/tmp/source.mp4", duration=6.0),
        _info(duration=3.075),
        [],
        (SolidWindow(start=1.4, end=2.6),),
        frame_timelines=(speed,),
    )

    assert check.status == "pass"
    assert timestamps == ()
