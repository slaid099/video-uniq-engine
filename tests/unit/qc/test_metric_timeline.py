"""Metric checks on trimmed, retimed and scene-changing timelines."""

from __future__ import annotations

from collections.abc import Callable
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
from video_uniq_engine.schemas.result.models import QcCheck, Segment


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
    ydif: tuple[float, ...] = (1.0, 1.0, 1.0),
) -> metrics.VideoMetrics:
    """Build measured video metrics without running FFmpeg."""
    return metrics.VideoMetrics(
        black=black,
        freeze=(),
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,) * len(ydif), ydif=ydif),
    )


def _profile(**overrides: object) -> QcProfile:
    """Build a QC profile with enabled expectations."""
    return QcProfile(expect=QcExpectations(), **overrides)


def _ordinary_frames(count: int = 3) -> NDArray[np.uint8]:
    """Return sampled frames that contain no black edge or corner."""
    return np.full((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), 128, dtype=np.uint8)


@pytest.mark.parametrize(
    ("check", "measurement"),
    [
        (metric_checks.ssim_check, "measure_ssim"),
        (metric_checks.psnr_check, "measure_psnr"),
        (metric_checks.vmaf_check, "measure_vmaf"),
    ],
)
def test_trimmed_source_skips_frame_comparisons(
    monkeypatch: pytest.MonkeyPatch,
    check: Callable[..., QcCheck],
    measurement: str,
) -> None:
    """A source seek shifts every frame, even when the duration stays close."""

    def fail(*args: object, **kwargs: object) -> float:
        raise AssertionError("frame comparison must not run on a shifted source")

    monkeypatch.setattr(metrics, measurement, fail)
    monkeypatch.setattr(metrics, "vmaf_available", lambda: True)

    result = check(_info(), _info(), _profile(source_start=0.15))

    assert result.status == "skip"
    assert result.reason == "time_map_required"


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


@pytest.mark.parametrize(
    ("check", "measurement"),
    [
        (metric_checks.ssim_check, "measure_ssim"),
        (metric_checks.psnr_check, "measure_psnr"),
        (metric_checks.vmaf_check, "measure_vmaf"),
    ],
)
def test_small_planned_duration_change_skips_frame_comparisons(
    monkeypatch: pytest.MonkeyPatch,
    check: Callable[..., QcCheck],
    measurement: str,
) -> None:
    """A 0.1 s jump cut shifts frames even though it stays under the old guard."""

    def fail(*args: object, **kwargs: object) -> float:
        raise AssertionError("frame comparison must not run on a shifted source")

    monkeypatch.setattr(metrics, measurement, fail)
    monkeypatch.setattr(metrics, "vmaf_available", lambda: True)

    result = check(
        _info(duration=6.0),
        _info(duration=5.9),
        _profile(expected_duration=5.9),
    )

    assert result.status == "skip"
    assert result.reason == "time_map_required"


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


def test_unmapped_duration_change_does_not_claim_identity_black(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A changed timeline without a map cannot inherit black by time alone."""
    monkeypatch.setattr(frames, "sample_frames", lambda path: _ordinary_frames())
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4", duration=6.0),
        _info(duration=5.8),
        _video(black=((1.8, 2.2),)),
        _video(black=((2.0, 2.4),)),
        _profile(expected_duration=5.8),
    )

    assert check.status == "fail"
    assert check.metrics["unexpected_black_intervals"] == 1


def test_frame_index_alignment_compares_a_frame_preserving_retime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A declared frame-index profile compares equal frame indices aligned."""
    calls: list[tuple[str, bool]] = []
    monkeypatch.setattr(metrics, "vmaf_available", lambda: True)

    def fake(name: str, value: float) -> object:
        def measure(*args: object, **kwargs: object) -> float:
            calls.append((name, bool(kwargs.get("frame_aligned"))))
            return value

        return measure

    for name, method, value in (
        ("ssim", "measure_ssim", 0.99),
        ("psnr", "measure_psnr", 40.0),
        ("vmaf", "measure_vmaf", 99.0),
    ):
        monkeypatch.setattr(metrics, method, fake(name, value))
    profile = QcProfile(
        temporal_mapping="segment_map",
        time_alignment="frame_index",
        expected_duration=2.0,
    )

    checks = (
        metric_checks.ssim_check(_info(), _info(), profile),
        metric_checks.psnr_check(_info(), _info(), profile),
        metric_checks.vmaf_check(_info(), _info(), profile),
    )

    assert [check.status for check in checks] == ["pass", "pass", "pass"]
    assert calls == [("ssim", True), ("psnr", True), ("vmaf", True)]


def test_frame_index_alignment_keeps_a_frame_map_blocked() -> None:
    """An explicit frame timeline still requires a map even when aligned."""
    profile = QcProfile(
        time_alignment="frame_index",
        frame_timelines=(FrameTimeline(source_fps=30.0, output_fps=30.0),),
    )

    check = metric_checks.ssim_check(_info(), _info(), profile)

    assert check.status == "skip"
    assert check.reason == "time_map_required"
