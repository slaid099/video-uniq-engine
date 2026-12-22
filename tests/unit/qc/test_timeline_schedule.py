"""Regression tests for exact frame schedules across mixed segment speeds."""

from __future__ import annotations

from video_uniq_engine.qc import uniform
from video_uniq_engine.schemas.qc.models import FrameTimeline
from video_uniq_engine.schemas.result.models import Segment


def test_uniform_mixed_segments_use_the_exact_source_frame_schedule() -> None:
    """A sample after mixed speeds compares against the frame it really shows."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=15.0)
    segments = (
        Segment(start=0.0, end=1.0, speed=0.9),
        Segment(start=1.0, end=2.0, speed=1.1),
    )
    source_categories = [
        frozenset(),
        frozenset(),
        frozenset({"black"}),
        frozenset(),
    ]
    output_categories = [
        frozenset(),
        frozenset(),
        frozenset(),
        frozenset(),
        frozenset({"black"}),
        frozenset(),
        frozenset(),
        frozenset(),
    ]

    flags = uniform._new_defect_flags(
        output_categories,
        source_categories,
        segments,
        frame_timelines=(timeline,),
        source_fps=30.0,
        output_fps=15.0,
    )

    assert flags == [False] * 8
