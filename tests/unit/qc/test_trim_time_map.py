"""Time-map regressions for pure ``time_trim`` without segment maps."""

from __future__ import annotations

import pytest

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.qc.temporal_baseline import expected_stats
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile


def test_time_trim_source_start_maps_without_segments() -> None:
    """A trim offset is a complete linear time map on its own."""
    assert frames.map_output_time_to_source(0.5, [], source_start=0.25) == pytest.approx(0.75)


def test_fractional_trim_maps_to_the_seek_selected_source_frame() -> None:
    """A 0.15 s seek at 30 fps starts on source frame five, not unaligned 0.15."""
    assert frames.map_output_time_to_source(
        0.0,
        [],
        source_start=0.15,
        source_fps=30.0,
    ) == pytest.approx(5 / 30)
    assert frames.map_output_time_to_source(
        1 / 30,
        [],
        source_start=0.15,
        source_fps=30.0,
    ) == pytest.approx(6 / 30)


def test_fractional_trim_baseline_starts_on_the_seek_selected_frame() -> None:
    """Flicker baseline diffs use source frames five onward, not four onward."""
    source_ydif = (50.0, 50.0, 50.0, 50.0, 99.0, 99.0, 20.0, 0.0, 20.0, 0.0)
    observed = (0.0, 20.0, 0.0, 20.0, 0.0)
    profile = QcProfile(
        expect=QcExpectations(),
        source_start=0.15,
        expected_fps=30.0,
    )

    expected = expected_stats(
        observed,
        (),
        metrics.SignalStats(yavg=(100.0,) * len(source_ydif), ydif=source_ydif),
        profile,
        (),
        30.0,
        30.0,
    )

    assert expected.ydif == observed


def test_flicker_fails_for_time_trim_without_segments() -> None:
    """A trimmed profile must not mirror observed flicker as the source baseline."""
    observed = (0.0, 20.0, 0.0, 20.0, 0.0, 20.0)
    video = metrics.VideoMetrics(
        black=(),
        freeze=(),
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,) * 6, ydif=observed),
    )
    source_stats = metrics.SignalStats(yavg=(100.0,) * 24, ydif=(0.5,) * 24)
    profile = QcProfile(
        expect=QcExpectations(),
        source_start=0.5,
        expected_fps=30.0,
    )

    check = metric_checks.flicker_check(
        video,
        source_stats,
        profile,
        source_fps=30.0,
        output_fps=30.0,
    )

    assert check.status == "fail"
    assert check.metrics["alternation_fraction"] == 1.0
    assert check.metrics["source_alternation_fraction"] == 0.0
