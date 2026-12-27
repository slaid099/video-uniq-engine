"""Unit tests for timeline-aware QC: frame maps, counts, rate and audio."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.qc import checks, frames, metrics, timeline, uniform
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import FrameTimeline, QcProfile, SolidWindow
from video_uniq_engine.schemas.result.models import QcReport, Segment
from video_uniq_engine.utils import ffmpeg


def _info(
    *,
    path: str = "/tmp/video.mp4",
    duration: float = 2.0,
    width: int = 320,
    height: int = 240,
    fps: float = 30.0,
    nominal_fps: float = 30.0,
    video_duration: float | None = 2.0,
    audio_duration: float | None = 2.0,
    audio_streams: int = 1,
    size_bytes: int | None = 1000,
) -> MediaInfo:
    """Build media info with QC defaults."""
    return MediaInfo(
        path=Path(path),
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        nominal_fps=nominal_fps,
        video_duration=video_duration,
        audio_duration=audio_duration,
        video_streams=1,
        audio_streams=audio_streams,
        other_streams=0,
        size_bytes=size_bytes,
    )


def _ordinary(count: int = 4) -> NDArray[np.uint8]:
    """Return frames that are neither solid-colored nor near-black."""
    sample = np.zeros((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), dtype=np.uint8)
    rows = np.arange(frames.SAMPLE_SIZE, dtype=np.uint8).reshape(1, frames.SAMPLE_SIZE, 1)
    columns = np.arange(frames.SAMPLE_SIZE, dtype=np.uint8).reshape(1, 1, frames.SAMPLE_SIZE)
    sample[:, :, :, 0] = (rows * 3) % 255
    sample[:, :, :, 1] = (columns * 5) % 255
    sample[:, :, :, 2] = ((rows + columns) * 2) % 255
    return sample


def _green(count: int) -> NDArray[np.uint8]:
    """Return solid green sample frames."""
    sample = np.zeros((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), dtype=np.uint8)
    sample[:, :, :, 1] = 255
    return sample


def _completed() -> subprocess.CompletedProcess[bytes]:
    """Build a successful completed process."""
    return subprocess.CompletedProcess(args=["ffmpeg"], returncode=0, stdout=b"", stderr=b"")


def _status(report: QcReport, name: str) -> str:
    """Return the status of one named QC check."""
    return next(check.status for check in report.checks if check.name == name)


def _install_metric_mocks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every always-on integrity guard return deterministic pass values."""
    video = metrics.VideoMetrics(
        black=(),
        freeze=(),
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,) * 4, ydif=(1.0,) * 4),
    )
    monkeypatch.setattr(metrics, "measure_video", lambda path: video)
    monkeypatch.setattr(
        metrics, "measure_audio", lambda path: metrics.AudioMetrics(-20.0, -1.0, -15.0)
    )


def _run_qc(
    monkeypatch: pytest.MonkeyPatch,
    *,
    output: MediaInfo | None = None,
    qc_profile: QcProfile | None = None,
    expected_duration: float | None = None,
    actual_frame_count: int | None = None,
    source_frames: NDArray[np.uint8] | None = None,
    output_frames: NDArray[np.uint8] | None = None,
    segments: list[Segment] | None = None,
    ydif: tuple[float, ...] | None = None,
    source_ydif: tuple[float, ...] | None = None,
) -> QcReport:
    """Run QC with deterministic samples and decodes."""
    source_info = _info(path="/tmp/source.mp4")
    output_info = output or _info(path="/tmp/output.mp4")
    source_sample = _ordinary() if source_frames is None else source_frames
    output_sample = _ordinary() if output_frames is None else output_frames

    def sample(path: Path) -> NDArray[np.uint8]:
        return source_sample if path == source_info.path else output_sample

    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: _completed())
    monkeypatch.setattr(frames, "sample_frames", sample)
    _install_metric_mocks(monkeypatch)
    if ydif is not None or source_ydif is not None:
        measured_output = (1.0, 1.0, 1.0, 1.0) if ydif is None else ydif
        measured_source = measured_output if source_ydif is None else source_ydif

        def measure(path: Path) -> metrics.VideoMetrics:
            values = measured_source if path == source_info.path else measured_output
            return metrics.VideoMetrics(
                black=(),
                freeze=(),
                crop=(320, 240, 0, 0),
                stats=metrics.SignalStats(yavg=(100.0,) * len(values), ydif=values),
            )

        monkeypatch.setattr(metrics, "measure_video", measure)
    return checks.run_qc(
        source=source_info,
        output=output_info,
        segments=segments if segments is not None else [Segment(start=0.0, end=2.0, speed=1.0)],
        expected_duration=output_info.duration if expected_duration is None else expected_duration,
        input_sha256="a" * 64,
        output_sha256="b" * 64,
        qc_profile=qc_profile,
        actual_frame_count=actual_frame_count,
    )


def test_frame_timeline_requires_a_complete_block() -> None:
    """A block map must cover exactly its block and stay in range."""
    with pytest.raises(ValueError):
        FrameTimeline(source_fps=30.0, output_fps=30.0, frame_map=(0, 1))
    with pytest.raises(ValueError):
        FrameTimeline(source_fps=30.0, output_fps=30.0, block=2, frame_map=(0,))
    with pytest.raises(ValueError):
        FrameTimeline(source_fps=30.0, output_fps=30.0, block=2, frame_map=(0, 2))


def test_blend_timeline_maps_the_first_output_frame_to_source_one() -> None:
    """A dropped first frame shifts every output timestamp by one frame."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=30.0, drop_first=True)

    assert timeline.map_time(0.0) == pytest.approx(1 / 30)
    assert timeline.map_time(0.5) == pytest.approx(16 / 30)


def test_repeat_timeline_maps_each_block_through_the_mapping() -> None:
    """A repeated frame maps back to the frame the block really shows."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=3,
        frame_map=(0, 1, 1),
    )

    assert timeline.map_time(0.0) == pytest.approx(0.0)
    assert timeline.map_time(1 / 30) == pytest.approx(1 / 30)
    assert timeline.map_time(4 / 30) == pytest.approx(4 / 30)
    assert timeline.map_time(6 / 30) == pytest.approx(6 / 30)


def test_speed_timeline_scales_output_time_by_the_output_rate() -> None:
    """A doubled rate maps one output second to two source seconds."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=60.0)

    assert timeline.map_time(0.5) == pytest.approx(1.0)
    assert timeline.map_time(1.0) == pytest.approx(2.0)


def test_chained_timelines_are_applied_in_reverse_profile_order() -> None:
    """Speed then blend maps output time back through blend, then speed."""
    speed = FrameTimeline(source_fps=10.0, output_fps=20.0)
    blend = FrameTimeline(source_fps=10.0, output_fps=10.0, drop_first=True)

    mapped = frames.map_output_time_to_source(
        0.5,
        [],
        frame_timelines=(speed, blend),
    )

    assert mapped == pytest.approx(1.2)


def test_trim_offset_is_added_after_the_frame_and_segment_maps() -> None:
    """The input seek offset stays the last step of the chain."""
    timeline = FrameTimeline(source_fps=20.0, output_fps=20.0, drop_first=True)
    segments = [Segment(start=0.0, end=2.0, speed=2.0)]

    mapped = frames.map_output_time_to_source(
        0.5,
        segments,
        frame_timelines=(timeline,),
        source_start=0.25,
        source_fps=10.0,
    )

    assert mapped == pytest.approx(0.25 + 1.1)


def test_qc_passes_a_matching_decoded_frame_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The independent frame count must match the planned timeline."""
    report = _run_qc(
        monkeypatch,
        qc_profile=QcProfile(expected_frame_count=59),
        actual_frame_count=59,
    )

    assert report.passed is True
    assert _status(report, "frame_count") == "pass"


def test_qc_warns_when_an_effect_shifts_the_frame_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An effect may shift frames beyond its declared tolerance without failing QC."""
    report = _run_qc(
        monkeypatch,
        qc_profile=QcProfile(expected_frame_count=124, frame_count_tolerance=1),
        actual_frame_count=122,
    )

    assert report.passed is True
    assert _status(report, "frame_count") == "warn"
    details = next(check.details for check in report.checks if check.name == "frame_count")
    assert "delta 2" in details


def test_qc_frame_count_tolerance_absorbs_a_seek_shift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A decode-accurate seek may shift the count by one frame."""
    report = _run_qc(
        monkeypatch,
        qc_profile=QcProfile(expected_frame_count=60, frame_count_tolerance=1),
        actual_frame_count=59,
    )

    assert _status(report, "frame_count") == "pass"


def test_qc_measures_the_frame_count_when_the_caller_has_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a supplied count QC decodes and counts the output itself."""
    calls: list[Path] = []

    def count(path: Path) -> int:
        calls.append(path)
        return 59

    monkeypatch.setattr(timeline, "count_video_frames", count)
    report = _run_qc(
        monkeypatch,
        qc_profile=QcProfile(expected_frame_count=59),
    )

    assert calls == [Path("/tmp/output.mp4")]
    assert _status(report, "frame_count") == "pass"


def test_qc_checks_the_planned_audio_duration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Audio shortened by a trim must match the planned remainder."""
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=1.7,
            video_duration=1.7,
            audio_duration=1.7,
        ),
        qc_profile=QcProfile(expected_audio_duration=1.7),
    )

    assert report.passed is True
    assert _status(report, "audio_duration") == "pass"


def test_qc_warns_about_audio_that_does_not_match_the_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An untrimmed audio tail is reported without failing QC."""
    report = _run_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", audio_duration=2.0),
        qc_profile=QcProfile(expected_audio_duration=1.5),
    )

    assert report.passed is True
    assert _status(report, "audio_duration") == "warn"


def test_qc_warns_when_audio_duration_is_unreported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unmeasurable audio stream cannot prove sync."""
    report = _run_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", audio_duration=None),
        qc_profile=QcProfile(expected_audio_duration=1.5),
    )

    assert report.passed is True
    assert _status(report, "audio_duration") == "warn"


def test_qc_uses_the_planned_timeline_rate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A planned 60 fps speed stage is checked against 60, not the source 30."""
    report = _run_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", fps=60.0, nominal_fps=60.0),
        qc_profile=QcProfile(expected_fps=60.0),
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"


def test_qc_warns_about_a_resampled_timeline_rate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The planned timeline rate leaves a five percent band and only warns."""
    report = _run_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", fps=30.0, nominal_fps=30.0),
        qc_profile=QcProfile(expected_fps=60.0),
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "warn"


def test_qc_accepts_a_noisy_average_on_a_short_vfr_clip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The stable nominal rate decides when the short-clip average is noisy."""
    report = _run_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", fps=36.64, nominal_fps=31.0),
        qc_profile=QcProfile(expected_fps=30.28),
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"


def test_qc_accepts_a_vfr_peak_above_the_planned_average(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A segment concat may peak above its planned average rate."""
    report = _run_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", fps=30.63, nominal_fps=32.0),
        qc_profile=QcProfile(expected_fps=30.197),
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"


def test_qc_uses_the_time_map_rate_when_no_rate_is_declared(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The last frame map names the planned rate when expected_fps is absent."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=60.0)
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=1.0,
            fps=60.0,
            nominal_fps=60.0,
            video_duration=1.0,
            audio_duration=1.0,
        ),
        qc_profile=QcProfile(frame_timelines=(timeline,)),
        expected_duration=1.0,
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"


def test_qc_warns_about_a_resampled_rate_from_the_time_map(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A frame map reports a real resample when expected_fps is absent."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=60.0)
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=1.0,
            fps=30.0,
            nominal_fps=30.0,
            video_duration=1.0,
            audio_duration=1.0,
        ),
        qc_profile=QcProfile(frame_timelines=(timeline,)),
        expected_duration=1.0,
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "warn"


def test_qc_speed_plan_checks_rate_duration_and_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 2x speed plan checks the doubled rate, shortened duration and count."""
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=1.0,
            fps=60.0,
            nominal_fps=60.0,
            video_duration=1.0,
            audio_duration=1.0,
        ),
        qc_profile=QcProfile(
            expected_fps=60.0,
            expected_duration=1.0,
            expected_frame_count=60,
        ),
        expected_duration=1.0,
        actual_frame_count=60,
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"
    assert _status(report, "duration") == "pass"
    assert _status(report, "frame_count") == "pass"


def test_qc_speed_plan_reports_a_timing_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A speed plan reports rate, duration and count mismatches as warnings."""
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=1.3,
            fps=30.0,
            nominal_fps=30.0,
            video_duration=1.3,
            audio_duration=1.3,
        ),
        qc_profile=QcProfile(
            expected_fps=60.0,
            expected_duration=1.0,
            expected_frame_count=60,
        ),
        expected_duration=1.0,
        actual_frame_count=45,
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "warn"
    assert _status(report, "duration") == "warn"
    assert _status(report, "frame_count") == "warn"


def test_qc_frame_repeat_plan_checks_rate_duration_and_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repeat plan keeps the rate and shortens duration and frame count."""
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=1.9,
            fps=30.0,
            nominal_fps=30.0,
            video_duration=1.9,
            audio_duration=1.9,
        ),
        qc_profile=QcProfile(
            expected_fps=30.0,
            expected_duration=1.9,
            expected_frame_count=57,
        ),
        expected_duration=1.9,
        actual_frame_count=57,
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"
    assert _status(report, "duration") == "pass"
    assert _status(report, "frame_count") == "pass"


def test_qc_frame_repeat_plan_reports_a_timing_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repeat plan reports rate, duration and count mismatches as warnings."""
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=2.2,
            fps=25.0,
            nominal_fps=25.0,
            video_duration=2.2,
            audio_duration=2.2,
        ),
        qc_profile=QcProfile(
            expected_fps=30.0,
            expected_duration=1.9,
            expected_frame_count=57,
        ),
        expected_duration=1.9,
        actual_frame_count=50,
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "warn"
    assert _status(report, "duration") == "warn"
    assert _status(report, "frame_count") == "warn"


def test_qc_segment_speed_plan_accepts_one_frame_margin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The widened 0.90-1.10 plan tolerates its declared one-frame boundary loss."""
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=2.0,
            fps=30.0,
            nominal_fps=33.0,
            video_duration=2.0,
            audio_duration=2.0,
        ),
        qc_profile=QcProfile(
            temporal_mapping="segment_map",
            expected_fps=30.0,
            expected_duration=2.0,
            expected_frame_count=60,
            frame_count_tolerance=1,
        ),
        expected_duration=2.0,
        actual_frame_count=59,
        segments=[
            Segment(start=0.0, end=1.0, speed=0.90),
            Segment(start=1.0, end=2.0, speed=1.10),
        ],
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"
    assert _status(report, "duration") == "pass"
    assert _status(report, "frame_count") == "pass"


def test_qc_segment_speed_plan_reports_a_timing_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The widened plan warns about a rate, duration and count beyond tolerance."""
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=2.4,
            fps=25.0,
            nominal_fps=25.0,
            video_duration=2.4,
            audio_duration=2.4,
        ),
        qc_profile=QcProfile(
            temporal_mapping="segment_map",
            expected_fps=30.0,
            expected_duration=2.0,
            expected_frame_count=60,
            frame_count_tolerance=1,
        ),
        expected_duration=2.0,
        actual_frame_count=57,
        segments=[
            Segment(start=0.0, end=1.0, speed=0.90),
            Segment(start=1.0, end=2.0, speed=1.10),
        ],
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "warn"
    assert _status(report, "duration") == "warn"
    assert _status(report, "frame_count") == "warn"


def test_qc_segment_speed_without_a_declared_rate_uses_speed_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a declared rate, the 0.90-1.10 segment bounds still accept the render."""
    report = _run_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=2.0,
            fps=30.0,
            nominal_fps=33.0,
            video_duration=2.0,
            audio_duration=2.0,
        ),
        qc_profile=QcProfile(temporal_mapping="segment_map"),
        expected_duration=2.0,
        segments=[
            Segment(start=0.0, end=1.0, speed=0.90),
            Segment(start=1.0, end=2.0, speed=1.10),
        ],
    )

    assert _status(report, "frame_rate") == "pass"


def test_qc_timeline_comparison_uses_the_frame_map(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A shuffled output compares against the frame it actually repeats."""
    timeline = FrameTimeline(
        source_fps=frames.SAMPLE_FPS,
        output_fps=frames.SAMPLE_FPS,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    report = _run_qc(
        monkeypatch,
        source_frames=_ordinary(4),
        output_frames=_ordinary(4),
        qc_profile=QcProfile(expected_fps=30.0, frame_timelines=(timeline,)),
        segments=[],
    )

    assert report.passed is True
    assert _status(report, "uniform_frames") == "pass"


def test_qc_compares_frames_when_segment_and_frame_maps_coexist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both maps chain back to the source and still detect a new solid scene."""
    timeline = FrameTimeline(source_fps=30.0, output_fps=60.0)
    report = _run_qc(
        monkeypatch,
        output_frames=_green(4),
        qc_profile=QcProfile(
            temporal_mapping="segment_map",
            frame_timelines=(timeline,),
        ),
    )

    assert report.passed is False
    assert _status(report, "uniform_frames") == "fail"


def test_qc_compares_frames_without_any_timeline_map(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing map falls back to identity and still proves a solid-color defect."""
    source_sample = _ordinary()
    output_sample = _green(4)

    def sample(path: Path) -> NDArray[np.uint8]:
        return source_sample if path == Path("/tmp/source.mp4") else output_sample

    monkeypatch.setattr(frames, "sample_frames", sample)
    check, timestamps = uniform.uniform_frame_check(
        _info(path="/tmp/source.mp4"),
        _info(path="/tmp/output.mp4"),
        [],
    )

    assert check.status == "fail"
    assert timestamps == (0.25,)


def test_qc_maps_inserted_black_flash_before_comparing_frames(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A source solid scene shifted by inserts is not a new uniform defect."""
    source_sample = _ordinary(8)
    source_sample[3:5] = 0
    output_sample = _ordinary(9)
    output_sample[1] = 0
    output_sample[3] = 0
    output_sample[5:7] = 0

    def sample(path: Path) -> NDArray[np.uint8]:
        return source_sample if path == Path("/tmp/source.mp4") else output_sample

    monkeypatch.setattr(frames, "sample_frames", sample)
    check, timestamps = uniform.uniform_frame_check(
        _info(path="/tmp/source.mp4"),
        _info(path="/tmp/output.mp4", duration=5.0, video_duration=5.0, audio_duration=5.0),
        [],
        (SolidWindow(start=0.5, end=1.0), SolidWindow(start=1.5, end=2.0)),
    )

    assert check.status == "pass"
    assert timestamps == ()


def test_qc_still_flags_a_new_defect_after_an_inserted_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Removing inserted time must not hide a genuinely new solid scene."""
    source_sample = _ordinary(8)
    output_sample = _ordinary(9)
    output_sample[1] = 0
    output_sample[3] = 0
    output_sample[5:7] = 0

    def sample(path: Path) -> NDArray[np.uint8]:
        return source_sample if path == Path("/tmp/source.mp4") else output_sample

    monkeypatch.setattr(frames, "sample_frames", sample)
    check, timestamps = uniform.uniform_frame_check(
        _info(path="/tmp/source.mp4"),
        _info(path="/tmp/output.mp4", duration=5.0, video_duration=5.0, audio_duration=5.0),
        [],
        (SolidWindow(start=0.5, end=1.0), SolidWindow(start=1.5, end=2.0)),
    )

    assert check.status == "fail"
    assert timestamps == (2.75,)


def test_count_video_frames_uses_a_decode_accurate_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The QC count comes from ``-count_frames`` and ignores metadata."""
    commands: list[list[str]] = []

    def execute(command: list[str]) -> subprocess.CompletedProcess[bytes]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout=b"123\n", stderr=b"")

    monkeypatch.setattr(ffmpeg, "ffprobe_binary", lambda: "ffprobe")
    monkeypatch.setattr(ffmpeg, "_execute", execute)

    assert ffmpeg.count_video_frames(Path("/tmp/output.mp4")) == 123
    assert "-count_frames" in commands[0]


def test_count_video_frames_rejects_a_missing_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A probe without a numeric frame count is a QC error."""
    monkeypatch.setattr(ffmpeg, "ffprobe_binary", lambda: "ffprobe")
    monkeypatch.setattr(
        ffmpeg,
        "_execute",
        lambda command: subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b""),
    )

    with pytest.raises(Exception, match="no usable frame count"):
        ffmpeg.count_video_frames(Path("/tmp/output.mp4"))


def test_sample_timestamp_returns_the_interval_center() -> None:
    """A sampled frame stands for the middle of its 0.5 s interval."""
    assert frames.sample_timestamp(0) == pytest.approx(0.25)
    assert frames.sample_timestamp(1) == pytest.approx(0.75)
    assert frames.sample_timestamp(3) == pytest.approx(1.75)


def test_uniform_boundary_maps_to_the_source_interval_that_started() -> None:
    """A speed map landing exactly on a sample boundary uses the later frame.

    The old nearest-center rounding picked the earlier interval at an exact
    boundary; a scene that starts there was then compared with the frame
    before the cut and failed QC.
    """
    timeline = FrameTimeline(
        source_fps=frames.SAMPLE_FPS,
        output_fps=frames.SAMPLE_FPS * 2.0,
    )
    source_categories = [
        frozenset({"black"}),
        frozenset(),
        frozenset(),
        frozenset(),
    ]
    output_categories = [frozenset()] * 4

    flags = uniform._new_defect_flags(
        output_categories,
        source_categories,
        [],
        frame_timelines=(timeline,),
    )

    assert flags == [False] * 4


def test_uniform_centered_timestamps_follow_a_repeat_map() -> None:
    """Centered samples compare against the frame each repeat really shows."""
    timeline = FrameTimeline(
        source_fps=frames.SAMPLE_FPS,
        output_fps=frames.SAMPLE_FPS,
        block=4,
        frame_map=(0, 0, 1, 2),
    )
    source_categories = [
        frozenset({"black"}),
        frozenset(),
        frozenset({"black"}),
        frozenset(),
    ]
    output_categories = [
        frozenset({"black"}),
        frozenset({"black"}),
        frozenset(),
        frozenset({"black"}),
    ]

    flags = uniform._new_defect_flags(
        output_categories,
        source_categories,
        [],
        frame_timelines=(timeline,),
    )

    assert flags == [False] * 4


def test_mixed_map_applies_timelines_then_segments_then_trim() -> None:
    """A mixed map inverts frame maps first, then segments, then the seek."""
    timeline = FrameTimeline(
        source_fps=frames.SAMPLE_FPS,
        output_fps=frames.SAMPLE_FPS,
        block=2,
        frame_map=(0, 0),
    )
    segments = [Segment(start=1.0, end=3.0, speed=2.0)]

    mapped = frames.map_output_time_to_source(
        0.5,
        segments,
        frame_timelines=(timeline,),
        source_start=0.5,
    )

    assert mapped == pytest.approx(2.5)


def test_interval_mapping_uses_both_centered_edges() -> None:
    """Both edges of a defect interval map through the same chain."""
    segments = [Segment(start=0.0, end=2.0, speed=1.0)]

    mapped = frames.map_output_interval_to_source(
        0.25,
        0.75,
        segments,
        source_start=0.5,
    )

    assert mapped == pytest.approx((0.75, 1.25))


def test_uniform_segment_boundary_uses_the_started_source_interval() -> None:
    """A segment speed landing on a sample boundary uses the later frame."""
    segments = [Segment(start=0.0, end=2.0, speed=2.0)]
    source_categories = [
        frozenset({"black"}),
        frozenset(),
        frozenset(),
        frozenset(),
    ]
    output_categories = [frozenset()] * 4

    flags = uniform._new_defect_flags(
        output_categories,
        source_categories,
        segments,
    )

    assert flags == [False] * 4


def test_inserted_interval_has_no_mapped_source_frame() -> None:
    """An interval that collapses inside an insert is an unmapped gap."""
    windows = (SolidWindow(start=1.0, end=1.5),)

    mapped = frames.map_output_interval_to_source(
        1.1,
        1.4,
        [],
        inserted_windows=windows,
    )

    assert mapped is None


def test_qc_retimed_segment_render_passes_with_centered_samples(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Widened 0.90-1.10 speeds keep an otherwise clean render passing."""
    report = _run_qc(
        monkeypatch,
        qc_profile=QcProfile(
            temporal_mapping="segment_map",
            expected_duration=2.0,
            expected_fps=30.0,
        ),
        segments=[
            Segment(start=0.0, end=1.0, speed=0.90),
            Segment(start=1.0, end=2.0, speed=1.10),
        ],
        source_frames=_ordinary(4),
        output_frames=_ordinary(4),
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"
    assert _status(report, "black_frames") == "pass"
    assert _status(report, "freeze") == "pass"
    assert _status(report, "flicker") == "pass"
    assert _status(report, "uniform_frames") == "pass"


def test_qc_retimed_segment_render_still_flags_a_new_solid_scene(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Centered segment mapping must not hide a real solid-color defect."""
    report = _run_qc(
        monkeypatch,
        qc_profile=QcProfile(
            temporal_mapping="segment_map",
            expected_duration=2.0,
            expected_fps=30.0,
        ),
        segments=[
            Segment(start=0.0, end=1.0, speed=0.90),
            Segment(start=1.0, end=2.0, speed=1.10),
        ],
        source_frames=_ordinary(4),
        output_frames=_green(4),
    )

    assert report.passed is False
    assert _status(report, "uniform_frames") == "fail"


def _block_map_ydif(adjacent: tuple[float, ...]) -> tuple[float, ...]:
    """Build two ``frame_repeat`` blocks that skip the source frames at the tail."""
    values = [0.0] * 10
    for block in range(2):
        start = block * 5
        values[start] = 0.0 if block == 0 else 20.5915
        values[start + 1] = adjacent[block % len(adjacent)]
        values[start + 3] = adjacent[(block + 1) % len(adjacent)]
    return tuple(values)


def test_qc_frame_repeat_block_jump_passes_flicker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A render with skipped source frames at block boundaries stays flicker-clean."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=5,
        frame_map=(0, 1, 1, 2, 2),
    )
    report = _run_qc(
        monkeypatch,
        qc_profile=QcProfile(expected_fps=30.0, frame_timelines=(timeline,)),
        segments=[],
        ydif=_block_map_ydif((5.0,)),
        source_ydif=(12.0,) * 12,
    )

    assert report.passed is True
    assert _status(report, "flicker") == "pass"


def test_qc_frame_repeat_block_keeps_real_flicker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Adjacent unique frames that alternate in brightness still fail QC."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=5,
        frame_map=(0, 1, 1, 2, 2),
    )
    report = _run_qc(
        monkeypatch,
        qc_profile=QcProfile(expected_fps=30.0, frame_timelines=(timeline,)),
        segments=[],
        ydif=_block_map_ydif((20.0, 1.0)),
        source_ydif=(12.0,) * 12,
    )

    assert report.passed is False
    assert _status(report, "flicker") == "fail"


def test_timeline_qc_fails_an_output_at_the_size_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The size gate runs with timeline profiles as well."""
    report = _run_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", size_bytes=2000),
    )

    check = next(item for item in report.checks if item.name == "output_size")
    assert check.status == "fail"
    assert check.reason == "output_too_large"
    assert report.passed is False
