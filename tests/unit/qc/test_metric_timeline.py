"""Metric checks on trimmed, retimed and scene-changing timelines."""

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
) -> metrics.VideoMetrics:
    """Build measured video metrics without running FFmpeg."""
    return metrics.VideoMetrics(
        black=black,
        freeze=freeze,
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,) * len(ydif), ydif=ydif),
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


def test_black_flash_black_interval_skips_the_inserted_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An inserted black clip shifts an inherited scene without hiding it."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4", duration=6.0),
        _info(duration=6.166667),
        _video(black=((1.0, 1.166667), (2.166667, 2.666667))),
        _video(black=((2.0, 2.5),)),
        _profile(
            expected_duration=6.166667,
            intentional_solid_windows=(SolidWindow(start=1.0, end=1.15),),
        ),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_unmapped_duration_change_is_a_gap_not_a_new_black(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A changed timeline without a map has no mapped source frame to blame."""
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


def test_segment_plan_gap_is_not_a_new_black_defect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A black interval past the mapped segments has no source frame."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(duration=2.0),
        _video(black=((1.2, 1.4),)),
        _video(),
        _profile(temporal_mapping="segment_map"),
        (Segment(start=0.0, end=1.0, speed=1.0),),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_black_on_a_mapped_source_frame_is_a_new_defect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A mapped black interval outside every source black interval still fails."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((0.5, 0.7),)),
        _video(),
        _profile(temporal_mapping="segment_map"),
        (Segment(start=0.0, end=2.0, speed=1.0),),
    )

    assert check.status == "fail"
    assert check.metrics["unexpected_black_intervals"] == 1


def test_black_maps_through_timelines_segments_and_trim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A frame map, segment plan and input seek chain into one source span."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    timeline = FrameTimeline(source_fps=frames.SAMPLE_FPS, output_fps=frames.SAMPLE_FPS)
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(duration=2.0),
        _video(black=((0.5, 1.0),)),
        _video(black=((1.0, 1.5),)),
        _profile(
            temporal_mapping="segment_map",
            frame_timelines=(timeline,),
            source_start=0.5,
        ),
        (Segment(start=0.0, end=2.0, speed=1.0),),
    )

    assert check.status == "pass"


def test_frame_repeat_freeze_is_explained_by_the_frame_map() -> None:
    """A freeze made only of declared repeated frames is not a stuck render."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(freeze=((1 / 30, 2 / 30),))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(5.0,))

    check = metric_checks.freeze_check(
        video,
        source_stats,
        _profile(frame_timelines=(timeline,), expected_fps=30.0),
    )

    assert check.metrics["unexplained_freeze_intervals"] == 0


def test_real_freeze_is_still_flagged_with_a_frame_timeline() -> None:
    """A freeze spanning distinct mapped source frames remains a defect."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=30.0)
    video = _video(freeze=((0.0, 0.3),))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(5.0,))

    check = metric_checks.freeze_check(
        video,
        source_stats,
        _profile(frame_timelines=(timeline,), expected_fps=30.0),
    )

    assert check.status == "fail"


def test_flicker_ignores_frame_repeat_differences() -> None:
    """Zero differences from repeated frames do not create alternation."""
    timeline = FrameTimeline(
        source_fps=frames.SAMPLE_FPS,
        output_fps=frames.SAMPLE_FPS,
        block=2,
        frame_map=(0, 0),
    )
    video = _video(ydif=(20.0, 0.0, 20.0, 0.0, 20.0, 0.0))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(20.0, 20.0, 20.0))

    check = metric_checks.flicker_check(
        video,
        source_stats,
        _profile(frame_timelines=(timeline,), expected_fps=frames.SAMPLE_FPS),
    )

    assert check.metrics["repeated_frames_ignored"] == 3


def test_real_flicker_is_still_flagged_with_repeated_frames() -> None:
    """Brightness alternation on non-repeated frames still fails."""
    timeline = FrameTimeline(
        source_fps=frames.SAMPLE_FPS,
        output_fps=frames.SAMPLE_FPS,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(ydif=(0.0, 0.0, 20.0, 0.0, 20.0, 0.0, 20.0, 0.0))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(1.0,) * 10)

    check = metric_checks.flicker_check(
        video,
        source_stats,
        _profile(frame_timelines=(timeline,), expected_fps=frames.SAMPLE_FPS),
    )

    assert check.status == "fail"
    assert check.metrics["repeated_frames_ignored"] == 2


def test_trim_offset_aligns_a_block_jump_with_the_source_span() -> None:
    """An input trim shifts the source span a block boundary is judged against."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    video = _video(ydif=(0.0, 0.0, 0.0, 0.0, 20.0, 0.0, 0.0, 0.0))
    source_ydif = [1.0] * 30
    source_ydif[18] = 12.0
    source_ydif[19] = 12.0
    source_stats = metrics.SignalStats(yavg=(10.0,) * 30, ydif=tuple(source_ydif))
    trimmed = _profile(
        frame_timelines=(timeline,),
        expected_fps=30.0,
        source_start=0.5,
    )

    check = metric_checks.flicker_check(
        video,
        source_stats,
        trimmed,
        source_fps=30.0,
    )
    untrimmed = metric_checks.flicker_check(
        video,
        source_stats,
        _profile(frame_timelines=(timeline,), expected_fps=30.0),
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert untrimmed.status == "fail"


def test_segment_gap_jump_is_judged_across_the_source_gap() -> None:
    """A jump-cut gap is motion the source really has, not brightness flicker."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=30.0)
    segments = (
        Segment(start=0.0, end=1.0, speed=1.0),
        Segment(start=1.15, end=2.0, speed=1.0),
    )
    ydif = [0.0] * 56
    ydif[30] = 20.0
    source_stats = metrics.SignalStats(yavg=(10.0,) * 70, ydif=(12.0,) * 70)
    profile = _profile(
        temporal_mapping="segment_map",
        frame_timelines=(timeline,),
        expected_fps=30.0,
    )

    check = metric_checks.flicker_check(
        _video(ydif=tuple(ydif)),
        source_stats,
        profile,
        segments,
        source_fps=30.0,
    )

    assert check.status == "pass"
    assert check.metrics["repeated_frames_ignored"] == 0
    assert check.metrics["ydif_p95"] == 0.0
