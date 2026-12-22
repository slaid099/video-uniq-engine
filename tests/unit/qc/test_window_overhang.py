"""Regression tests for frame-rounded inserted windows in QC."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile, SolidWindow


def _info(*, path: str = "/tmp/output.mp4", fps: float = 30.0) -> MediaInfo:
    """Build media info with deterministic defaults."""
    return MediaInfo(
        path=Path(path),
        duration=2.0,
        width=320,
        height=240,
        fps=fps,
        nominal_fps=fps,
        video_duration=2.0,
        audio_duration=2.0,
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


def _ordinary(count: int = 3) -> NDArray[np.uint8]:
    """Return sampled frames without any solid defect."""
    return np.full((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), 128, dtype=np.uint8)


def _sampled(black_index: int, count: int = 3) -> NDArray[np.uint8]:
    """Return sampled frames with one full-black sample."""
    sampled = np.full((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), 128, dtype=np.uint8)
    sampled[black_index] = 0
    return sampled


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


def test_non_aligned_window_overhang_is_inserted_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A declared window covers the extra frames produced by frame rounding."""
    window = SolidWindow(start=0.71, end=0.86)

    assert (
        frames.map_output_interval_to_source(
            0.733333,
            0.9,
            (),
            inserted_windows=(window,),
            output_fps=30.0,
            source_fps=30.0,
        )
        is None
    )
    assert (
        frames.map_output_sample_to_source(
            0.88,
            (),
            inserted_windows=(window,),
            output_fps=30.0,
            source_fps=30.0,
        )
        is None
    )
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(black=((0.733333, 0.9),)),
        _video(),
        _profile(intentional_solid_windows=(window,)),
    )

    assert check.status == "pass"
    assert check.metrics["unexpected_black_intervals"] == 0


def test_window_overhang_is_skipped_by_edge_scan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An edge sample on the frame-rounding overhang stays a gap."""
    window = SolidWindow(start=0.71, end=0.86)

    def sample(path: Path) -> NDArray[np.uint8]:
        return _ordinary() if path == Path("/tmp/source.mp4") else _sampled(1, count=2)

    monkeypatch.setattr(frames, "sample_frames", sample)
    monkeypatch.setattr(frames, "sample_timestamp", lambda index: (0.25, 0.88)[index])
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(),
        _video(),
        _profile(intentional_solid_windows=(window,)),
    )

    assert check.status == "pass"
    assert check.metrics["black_frame_frames"] == 0
