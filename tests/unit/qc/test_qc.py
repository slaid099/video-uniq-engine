"""Unit tests for deterministic QC checks."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import checks, frames, metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import (
    DEFAULT_MAX_OUTPUT_BYTES,
    Geometry,
    OutputColor,
    QcExpectations,
    QcProfile,
    SolidWindow,
    output_size_limit,
)
from video_uniq_engine.schemas.result.models import QcCheck, QcReport, Segment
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
    video_streams: int = 1,
    audio_streams: int = 1,
    other_streams: int = 0,
    pix_fmt: str | None = None,
    color_range: str | None = None,
    colorspace: str | None = None,
    size_bytes: int | None = 1000,
) -> MediaInfo:
    """Build media info with sensible QC defaults."""
    return MediaInfo(
        path=Path(path),
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        nominal_fps=nominal_fps,
        video_duration=video_duration,
        audio_duration=audio_duration,
        video_streams=video_streams,
        audio_streams=audio_streams,
        other_streams=other_streams,
        pix_fmt=pix_fmt,
        color_range=color_range,
        colorspace=colorspace,
        size_bytes=size_bytes,
    )


def _segment(start: float, end: float, speed: float) -> Segment:
    """Build one segment."""
    return Segment(start=start, end=end, speed=speed)


def _frames(color: tuple[int, int, int], count: int = 4) -> NDArray[np.uint8]:
    """Return ``count`` identical solid-color 64x64 RGB frames."""
    sample = np.zeros((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), dtype=np.uint8)
    sample[:, :, :, :] = color
    return sample


def _ordinary(count: int = 4) -> NDArray[np.uint8]:
    """Return frames that are neither solid-colored nor near-black."""
    sample = np.zeros((count, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), dtype=np.uint8)
    rows = np.arange(frames.SAMPLE_SIZE, dtype=np.uint8).reshape(1, frames.SAMPLE_SIZE, 1)
    columns = np.arange(frames.SAMPLE_SIZE, dtype=np.uint8).reshape(1, 1, frames.SAMPLE_SIZE)
    sample[:, :, :, 0] = (rows * 3) % 255
    sample[:, :, :, 1] = (columns * 5) % 255
    sample[:, :, :, 2] = ((rows + columns) * 2) % 255
    return sample


def _completed(stdout: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    """Build a successful completed process."""
    return subprocess.CompletedProcess(args=["ffmpeg"], returncode=0, stdout=stdout, stderr=b"")


def _status(report: QcReport, name: str) -> str:
    """Return the status of one named QC check."""
    return next(check.status for check in report.checks if check.name == name)


@pytest.mark.parametrize(
    ("color", "category"),
    [
        ((0, 255, 0), "green"),
        ((255, 0, 255), "magenta"),
        ((128, 128, 128), "gray"),
        ((0, 0, 0), "black"),
    ],
)
def test_classify_frames_detects_solid_colors(
    color: tuple[int, int, int],
    category: str,
) -> None:
    """Solid green, magenta, gray and black frames are classified."""
    categories = frames.classify_frames(_frames(color))

    assert categories == [frozenset({category})] * 4


def test_classify_frames_accepts_ordinary_content() -> None:
    """A textured frame is not a uniform-color defect."""
    assert frames.classify_frames(_ordinary()) == [frozenset()] * 4


def test_classify_frames_rejects_wrong_shape() -> None:
    """The classifier only accepts the documented sample shape."""
    with pytest.raises(ValueError):
        frames.classify_frames(np.zeros((4, 32, 32, 3), dtype=np.uint8))


@pytest.mark.parametrize(
    ("flags", "runs"),
    [
        ([], []),
        ([True], []),
        ([True, False, True], []),
        ([True, True], [0]),
        ([False, True, True, False, True, True, True], [1, 4]),
        ([True, True, True], [0]),
    ],
)
def test_find_suspicious_runs_requires_two_adjacent_frames(
    flags: list[bool],
    runs: list[int],
) -> None:
    """A defect needs at least two neighbouring sampled frames."""
    assert frames.find_suspicious_runs(flags) == runs


def test_map_output_time_to_source_uses_segment_speeds() -> None:
    """Output timestamps map through cumulative scaled segment durations."""
    segments = [_segment(0.0, 2.0, 1.0), _segment(2.0, 4.0, 2.0)]

    assert frames.map_output_time_to_source(0.5, segments) == pytest.approx(0.5)
    assert frames.map_output_time_to_source(2.5, segments) == pytest.approx(3.0)
    assert frames.map_output_time_to_source(10.0, segments) == pytest.approx(4.0)


def test_map_output_time_falls_back_to_identity_without_segments() -> None:
    """An empty segment map keeps the output timeline as the source timeline."""
    assert frames.map_output_time_to_source(1.0, []) == pytest.approx(1.0)


def test_map_output_time_subtracts_declared_inserted_windows() -> None:
    """An inserted clip does not advance the source timeline."""
    windows = [SolidWindow(start=1.0, end=1.5)]

    assert frames.map_output_time_to_source(0.5, [], inserted_windows=windows) == pytest.approx(0.5)
    assert frames.map_output_time_to_source(1.25, [], inserted_windows=windows) == pytest.approx(
        1.0
    )
    assert frames.map_output_time_to_source(2.25, [], inserted_windows=windows) == pytest.approx(
        1.75
    )


def test_sample_frames_shapes_raw_rgb_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Raw RGB24 bytes are reshaped into 64x64 frames."""
    payload = bytes([255, 0, 0]) * (frames.SAMPLE_SIZE * frames.SAMPLE_SIZE) * 2
    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: _completed(stdout=payload))

    sampled = frames.sample_frames(Path("video.mp4"))

    assert sampled.shape == (2, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3)
    assert sampled.dtype == np.uint8


def test_sample_frames_handles_empty_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty sample stream yields zero frames instead of crashing."""
    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: _completed(stdout=b""))

    sampled = frames.sample_frames(Path("video.mp4"))

    assert sampled.shape == (0, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3)


def test_sample_frames_rejects_partial_frame(monkeypatch: pytest.MonkeyPatch) -> None:
    """A truncated RGB stream is a QC error, not silently dropped."""
    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: _completed(stdout=b"\x00\x01"))

    with pytest.raises(EngineError) as excinfo:
        frames.sample_frames(Path("video.mp4"))

    assert excinfo.value.code == "qc_error"


def test_decode_check_passes_on_clean_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    """A successful decode is a passing check."""
    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: _completed())

    check = checks._decode_check("video_decode", Path("video.mp4"), "0:v:0")

    assert check.status == "pass"


def test_decode_check_fails_on_broken_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    """A decode error is a failing check with the FFmpeg explanation."""

    def fail(args: object) -> None:
        raise EngineError("ffmpeg_failed", "invalid data")

    monkeypatch.setattr(ffmpeg, "run_ffmpeg", fail)

    check = checks._decode_check("video_decode", Path("video.mp4"), "0:v:0")

    assert check.status == "fail"
    assert "invalid data" in check.details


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


def _run_clean_qc(
    monkeypatch: pytest.MonkeyPatch,
    *,
    source: MediaInfo | None = None,
    output: MediaInfo | None = None,
    source_frames: NDArray[np.uint8] | None = None,
    output_frames: NDArray[np.uint8] | None = None,
    input_sha256: str = "a" * 64,
    output_sha256: str = "b" * 64,
    expected_duration: float = 2.0,
    segments: list[Segment] | None = None,
    qc_profile: QcProfile | None = None,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
    max_output_bytes_source: str = "default",
) -> QcReport:
    """Run QC with deterministic frame samples and successful decodes."""
    source_info = source or _info(path="/tmp/source.mp4")
    output_info = output or _info(path="/tmp/output.mp4")
    source_sample = _ordinary() if source_frames is None else source_frames
    output_sample = _ordinary() if output_frames is None else output_frames

    def sample(path: Path) -> NDArray[np.uint8]:
        return source_sample if path == source_info.path else output_sample

    mapping = segments if segments is not None else [_segment(0.0, 2.0, 1.0)]
    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: _completed())
    monkeypatch.setattr(frames, "sample_frames", sample)
    _install_metric_mocks(monkeypatch)
    return checks.run_qc(
        source=source_info,
        output=output_info,
        segments=mapping,
        expected_duration=expected_duration,
        input_sha256=input_sha256,
        output_sha256=output_sha256,
        qc_profile=qc_profile,
        max_output_bytes=max_output_bytes,
        max_output_bytes_source=max_output_bytes_source,
    )


def test_clean_render_passes_qc(monkeypatch: pytest.MonkeyPatch) -> None:
    """A matching render passes every check, including the integrity guard."""
    report = _run_clean_qc(monkeypatch)

    assert report.passed is True
    assert all(check.status == "pass" for check in report.checks)
    assert {"audio_level", "black_frames", "crop", "flicker", "freeze"} <= {
        check.name for check in report.checks
    }
    assert report.suspicious_timestamps == ()


def test_qc_fails_when_output_hash_matches_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unchanged file is never a successful output."""
    report = _run_clean_qc(
        monkeypatch,
        input_sha256="same",
        output_sha256="same",
    )

    assert report.passed is False
    assert _status(report, "output_hash") == "fail"


def test_qc_warns_on_duration_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    """A duration outside the tolerance is reported without failing QC."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", duration=2.5, video_duration=2.5),
    )

    assert report.passed is True
    assert _status(report, "duration") == "warn"


def test_qc_reports_the_declared_expectation_duration() -> None:
    """``expect.duration`` is reported, not treated as a blocking contract."""
    check = checks._duration_check(
        _info(path="/tmp/output.mp4", duration=2.0),
        2.0,
        QcProfile(expect=QcExpectations(duration=3.0)),
    )

    assert check.status == "warn"


def test_qc_warns_on_audio_video_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Audio and video ends are reported as a warning, not a failure."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            video_duration=2.0,
            audio_duration=2.6,
        ),
    )

    assert report.passed is True
    assert _status(report, "av_duration") == "warn"


def test_qc_fails_when_expected_audio_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Input with audio requires output with audio."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            audio_streams=0,
            audio_duration=None,
        ),
    )

    assert report.passed is False
    assert _status(report, "audio_stream") == "fail"
    assert _status(report, "audio_decode") == "warn"
    assert _status(report, "av_duration") == "warn"


def test_qc_fails_on_extra_video_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unexpected extra streams are a failure."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", video_streams=2),
    )

    assert report.passed is False
    assert _status(report, "video_stream") == "fail"


def test_qc_fails_on_frame_size_and_warns_on_rate_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Geometry must survive the render; a rate change only warns."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            width=640,
            height=480,
            fps=25.0,
            nominal_fps=25.0,
        ),
    )

    assert report.passed is False
    assert _status(report, "frame_size") == "fail"
    assert _status(report, "frame_rate") == "warn"


@pytest.mark.parametrize(("speed", "output_rate"), [(0.5, 15.0), (2.0, 60.0)])
def test_qc_frame_rate_accepts_planned_speed_extremes(
    monkeypatch: pytest.MonkeyPatch,
    speed: float,
    output_rate: float,
) -> None:
    """The allowed 0.5 and 2.0 speed factors are not frame-rate drift."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=4.0,
            fps=output_rate,
            nominal_fps=output_rate,
            video_duration=4.0,
            audio_duration=4.0,
        ),
        expected_duration=4.0,
        segments=[_segment(0.0, 2.0, speed)],
    )

    assert _status(report, "frame_rate") == "pass"


def test_qc_frame_rate_accepts_vfr_inside_the_planned_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mixed speeds keep the average rate inside the planned VFR band."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            fps=29.666667,
            nominal_fps=29.666667,
        ),
        segments=[
            _segment(0.0, 1.0, 0.96),
            _segment(1.0, 2.0, 1.04),
        ],
    )

    assert _status(report, "frame_rate") == "pass"


def test_qc_frame_rate_ignores_guessed_maximum_fps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FFmpeg 8 VFR output without audio reports a guessed 1000000 r_frame_rate."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            fps=30.0,
            nominal_fps=1_000_000.0,
        ),
        segments=[
            _segment(0.0, 1.0, 0.96),
            _segment(1.0, 2.0, 1.04),
        ],
    )

    assert _status(report, "frame_rate") == "pass"


def test_qc_frame_rate_average_fallback_warns_on_a_real_rate_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The average still reports a real rate change behind a guessed nominal rate."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=2.0,
            fps=30.0,
            nominal_fps=1_000_000.0,
            video_duration=2.0,
            audio_duration=2.0,
        ),
        expected_duration=2.0,
        segments=[_segment(0.0, 2.0, 2.0)],
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "warn"


def test_qc_frame_rate_warns_on_resampling_outside_the_planned_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 25 fps CFR output is reported when the plan requires 60 fps."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=2.0,
            fps=25.0,
            nominal_fps=25.0,
            video_duration=2.0,
            audio_duration=2.0,
        ),
        expected_duration=2.0,
        segments=[_segment(0.0, 2.0, 2.0)],
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "warn"


def test_qc_frame_rate_warns_without_a_segment_map() -> None:
    """An absent plan cannot prove frame-rate drift, so QC warns."""
    check = checks._frame_rate_check(
        _info(),
        _info(path="/tmp/output.mp4"),
        [],
    )

    assert check.status == "warn"


def test_qc_fails_on_new_solid_color_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two new adjacent solid-color frames fail QC with timestamps."""
    output_frames = np.concatenate([_ordinary(1), _frames((0, 255, 0), 3)])
    report = _run_clean_qc(monkeypatch, output_frames=output_frames)

    assert report.passed is False
    assert _status(report, "uniform_frames") == "fail"
    assert report.suspicious_timestamps == (0.75,)


def test_intentional_black_windows_do_not_fail_uniform_frames(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two sampled black flashes are declared output, not solid-color defects."""
    output_frames = np.concatenate([_ordinary(1), _frames((0, 0, 0), 2), _ordinary(1)])
    report = _run_clean_qc(
        monkeypatch,
        output_frames=output_frames,
        qc_profile=QcProfile(
            intentional_solid_windows=(
                SolidWindow(start=0.7, end=0.8),
                SolidWindow(start=1.2, end=1.3),
            )
        ),
    )

    assert report.passed is True
    assert _status(report, "uniform_frames") == "pass"
    assert report.suspicious_timestamps == ()


def test_intentional_window_does_not_hide_a_distant_solid_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A declared flash only explains frames inside its sampled interval."""
    output_frames = np.concatenate([_ordinary(2), _frames((0, 0, 0), 2), _ordinary(1)])
    report = _run_clean_qc(
        monkeypatch,
        source_frames=_ordinary(5),
        output_frames=output_frames,
        qc_profile=QcProfile(intentional_solid_windows=(SolidWindow(start=0.7, end=0.8),)),
    )

    assert report.passed is False
    assert _status(report, "uniform_frames") == "fail"
    assert report.suspicious_timestamps == (1.25,)


def test_source_solid_scene_is_not_a_false_positive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A uniform scene already present in the source passes QC."""
    green = _frames((0, 255, 0), 5)
    report = _run_clean_qc(monkeypatch, source_frames=green, output_frames=green)

    assert report.passed is True
    assert _status(report, "uniform_frames") == "pass"


def test_sampling_failure_is_a_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unreliable comparison is a warning, never a failure."""

    def fail(path: Path) -> NDArray[np.uint8]:
        raise EngineError("ffmpeg_failed", "sampling broke")

    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: _completed())
    monkeypatch.setattr(frames, "sample_frames", fail)
    _install_metric_mocks(monkeypatch)
    report = checks.run_qc(
        source=_info(path="/tmp/source.mp4"),
        output=_info(path="/tmp/output.mp4"),
        segments=[_segment(0.0, 2.0, 1.0)],
        expected_duration=2.0,
        input_sha256="a" * 64,
        output_sha256="b" * 64,
    )

    assert report.passed is True
    assert _status(report, "uniform_frames") == "warn"


def test_tiny_output_skips_the_uniform_comparison(monkeypatch: pytest.MonkeyPatch) -> None:
    """A two-pixel crop cannot be judged for new solid-color scenes."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", width=2, height=2),
        qc_profile=QcProfile(expected_geometry=Geometry(width=2, height=2)),
    )

    assert report.passed is True
    assert _status(report, "uniform_frames") == "warn"


def test_empty_sampling_is_a_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    """No sampled frames cannot prove a defect, so QC warns."""
    empty = np.empty((0, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), dtype=np.uint8)
    report = _run_clean_qc(monkeypatch, source_frames=empty, output_frames=empty)

    assert report.passed is True
    assert _status(report, "uniform_frames") == "warn"


def test_short_source_is_clamped_for_the_solid_color_comparison(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A source shorter than the sample keeps comparing its last known frame."""
    report = _run_clean_qc(
        monkeypatch,
        source_frames=_ordinary(1),
        output_frames=_frames((0, 255, 0), 4),
    )

    assert report.passed is False
    assert _status(report, "uniform_frames") == "fail"


def test_missing_stream_durations_are_a_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unreported stream durations cannot prove A/V drift."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            video_duration=None,
            audio_duration=None,
        ),
    )

    assert report.passed is True
    assert _status(report, "av_duration") == "warn"


def test_identity_qc_profile_maps_frames_without_a_segment_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An identity profile compares output frames linearly with the source."""
    profile = QcProfile(temporal_mapping="identity", audio="preserve")
    report = _run_clean_qc(monkeypatch, segments=[], qc_profile=profile)

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"
    assert _status(report, "uniform_frames") == "pass"


def test_qc_profile_overrides_expected_geometry(monkeypatch: pytest.MonkeyPatch) -> None:
    """A profile geometry expectation replaces the source frame size."""
    profile = QcProfile(
        temporal_mapping="identity",
        expected_geometry=Geometry(width=640, height=480),
    )
    report = _run_clean_qc(monkeypatch, qc_profile=profile)

    assert report.passed is False
    assert _status(report, "frame_size") == "fail"


def test_qc_profile_accepts_a_dropped_audio_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An effect that drops audio declares the expected silent output."""
    profile = QcProfile(temporal_mapping="identity", audio="drop")
    report = _run_clean_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", audio_streams=0, audio_duration=None),
        qc_profile=profile,
    )

    assert report.passed is True
    assert _status(report, "audio_stream") == "pass"


def test_qc_profile_rejects_unexpected_audio_presence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A dropped-audio profile fails when the output still carries audio."""
    profile = QcProfile(temporal_mapping="identity", audio="drop")
    report = _run_clean_qc(monkeypatch, qc_profile=profile)

    assert report.passed is False
    assert _status(report, "audio_stream") == "fail"


def test_segment_map_profile_still_uses_the_planned_speeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit segment-map profile keeps the planned frame-rate band."""
    profile = QcProfile(temporal_mapping="segment_map", audio="preserve")
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            duration=4.0,
            fps=60.0,
            nominal_fps=60.0,
            video_duration=4.0,
            audio_duration=4.0,
        ),
        expected_duration=4.0,
        segments=[_segment(0.0, 2.0, 2.0)],
        qc_profile=profile,
    )

    assert report.passed is True
    assert _status(report, "frame_rate") == "pass"


def test_color_profile_checks_pixel_format_range_and_colorspace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A color profile pins yuv420p, tv and BT.709 on the output."""
    report = _run_clean_qc(
        monkeypatch,
        source=_info(
            path="/tmp/source.mp4",
            pix_fmt="yuv420p",
            color_range="pc",
            colorspace="bt709",
        ),
        output=_info(
            path="/tmp/output.mp4",
            pix_fmt="yuv420p",
            color_range="tv",
            colorspace="bt709",
        ),
        qc_profile=QcProfile(output_color=OutputColor()),
    )

    assert report.passed is True
    assert _status(report, "pixel_format") == "pass"
    assert _status(report, "color_range") == "pass"
    assert _status(report, "colorspace") == "pass"


def test_color_profile_fails_on_a_noncanonical_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """10-bit, full-range or non-709 output violates the color contract."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            pix_fmt="yuv420p10le",
            color_range="pc",
            colorspace="smpte170m",
        ),
        qc_profile=QcProfile(output_color=OutputColor()),
    )

    assert report.passed is False
    assert _status(report, "pixel_format") == "fail"
    assert _status(report, "color_range") == "fail"
    assert _status(report, "colorspace") == "fail"


def test_profiles_without_output_color_skip_the_color_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Geometry profiles keep their original set of QC checks."""
    report = _run_clean_qc(monkeypatch, qc_profile=QcProfile())

    assert "pixel_format" not in {check.name for check in report.checks}
    assert "color_range" not in {check.name for check in report.checks}
    assert "colorspace" not in {check.name for check in report.checks}


def test_color_adjusted_profile_ignores_a_new_gray_scene(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Desaturating an active color effect is not a new solid-color defect."""
    source = _frames((0, 200, 0), 5)
    output = _frames((128, 128, 128), 5)

    plain = _run_clean_qc(monkeypatch, source_frames=source, output_frames=output)
    adjusted = _run_clean_qc(
        monkeypatch,
        source_frames=source,
        output_frames=output,
        qc_profile=QcProfile(color_adjusted=True),
    )

    assert plain.passed is False
    assert _status(plain, "uniform_frames") == "fail"
    assert adjusted.passed is True
    assert _status(adjusted, "uniform_frames") == "pass"


def test_color_adjusted_profile_still_detects_new_black_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ignoring gray must not hide black flashes or other solid colors."""
    source = _frames((0, 200, 0), 5)
    output = _frames((0, 0, 0), 5)
    report = _run_clean_qc(
        monkeypatch,
        source_frames=source,
        output_frames=output,
        qc_profile=QcProfile(color_adjusted=True),
    )

    assert report.passed is False
    assert _status(report, "uniform_frames") == "fail"


_SOURCE_SIZE = 3_782_355
_LIMIT = 2 * _SOURCE_SIZE


def _size_check(report: QcReport) -> QcCheck:
    """Return the output_size check of a report."""
    return next(check for check in report.checks if check.name == "output_size")


def test_output_size_accepts_one_byte_below_the_doubled_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The strict gate passes at 2S-1 and still reports a near-cap size."""
    report = _run_clean_qc(
        monkeypatch,
        source=_info(path="/tmp/source.mp4", size_bytes=_SOURCE_SIZE),
        output=_info(path="/tmp/output.mp4", size_bytes=_LIMIT - 1),
    )

    check = _size_check(report)
    assert check.status == "pass"
    assert check.reason is None
    assert report.passed is True
    assert check.metrics["limit_bytes"] == _LIMIT
    assert check.metrics["cap_hit"] is True


def test_output_size_fails_at_exactly_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A size equal to the limit is a failure, never a pass."""
    report = _run_clean_qc(
        monkeypatch,
        source=_info(path="/tmp/source.mp4", size_bytes=_SOURCE_SIZE),
        output=_info(path="/tmp/output.mp4", size_bytes=_LIMIT),
    )

    check = _size_check(report)
    assert check.status == "fail"
    assert check.reason == "output_too_large"
    assert report.passed is False


def test_explicit_cap_below_the_doubled_source_cuts_by_the_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``M < 2S`` bounds the limit by M at both sides of the boundary."""
    source = _info(path="/tmp/source.mp4", size_bytes=_SOURCE_SIZE)
    cap = 1_000_000
    below = _run_clean_qc(
        monkeypatch,
        source=source,
        output=_info(path="/tmp/output.mp4", size_bytes=cap - 1),
        max_output_bytes=cap,
        max_output_bytes_source="external",
    )
    at_limit = _run_clean_qc(
        monkeypatch,
        source=source,
        output=_info(path="/tmp/output.mp4", size_bytes=cap),
        max_output_bytes=cap,
        max_output_bytes_source="external",
    )

    assert _size_check(below).status == "pass"
    assert _size_check(below).metrics["limit_bytes"] == cap
    assert _size_check(at_limit).status == "fail"
    assert _size_check(at_limit).reason == "output_too_large"


def test_default_cap_is_fifty_megabytes_with_default_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without an explicit cap the report names the engine default."""
    report = _run_clean_qc(
        monkeypatch,
        source=_info(path="/tmp/source.mp4", size_bytes=1000),
        output=_info(path="/tmp/output.mp4", size_bytes=1500),
    )

    check = _size_check(report)
    assert check.status == "pass"
    assert check.metrics["max_output_bytes"] == DEFAULT_MAX_OUTPUT_BYTES
    assert check.metrics["max_output_bytes_source"] == "default"
    assert check.metrics["limit_bytes"] == 2000


def test_explicit_cap_equal_to_the_default_is_external(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicitly passed default value keeps the external source."""
    report = _run_clean_qc(
        monkeypatch,
        source=_info(path="/tmp/source.mp4", size_bytes=1000),
        output=_info(path="/tmp/output.mp4", size_bytes=1500),
        max_output_bytes=DEFAULT_MAX_OUTPUT_BYTES,
        max_output_bytes_source="external",
    )

    check = _size_check(report)
    assert check.status == "pass"
    assert check.metrics["max_output_bytes_source"] == "external"


def test_cap_above_two_hundred_megabytes_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The engine keeps no upper bound on the external cap."""
    report = _run_clean_qc(
        monkeypatch,
        source=_info(path="/tmp/source.mp4", size_bytes=1_000_000),
        output=_info(path="/tmp/output.mp4", size_bytes=1_999_999),
        max_output_bytes=500_000_000,
        max_output_bytes_source="external",
    )

    check = _size_check(report)
    assert check.status == "pass"
    assert check.metrics["max_output_bytes"] == 500_000_000
    assert check.metrics["limit_bytes"] == 2_000_000


@pytest.mark.parametrize("size", [None, 0, -1])
def test_unreadable_output_size_fails_closed(
    size: int | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing or non-positive output size can never pass."""
    report = _run_clean_qc(
        monkeypatch,
        source=_info(path="/tmp/source.mp4", size_bytes=1000),
        output=_info(path="/tmp/output.mp4", size_bytes=size),
    )

    check = _size_check(report)
    assert check.status == "fail"
    assert check.reason == "output_size_unreadable"
    assert check.metrics["actual_size_bytes"] == size
    assert check.metrics["cap_hit"] is False


@pytest.mark.parametrize("size", [None, 0, -1])
def test_unreadable_source_size_fails_closed(
    size: int | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unreadable source size fails instead of falling back to the cap."""
    report = _run_clean_qc(
        monkeypatch,
        source=_info(path="/tmp/source.mp4", size_bytes=size),
        output=_info(path="/tmp/output.mp4", size_bytes=1000),
    )

    check = _size_check(report)
    assert check.status == "fail"
    assert check.reason == "output_size_unreadable"
    assert check.metrics["limit_bytes"] is None


def test_cap_hit_boundary_is_inclusive(monkeypatch: pytest.MonkeyPatch) -> None:
    """95 percent of the limit flags the cap; one byte less does not."""
    source = _info(path="/tmp/source.mp4", size_bytes=_SOURCE_SIZE)
    at_edge = _run_clean_qc(
        monkeypatch,
        source=source,
        output=_info(path="/tmp/output.mp4", size_bytes=7_186_475),
    )
    below_edge = _run_clean_qc(
        monkeypatch,
        source=source,
        output=_info(path="/tmp/output.mp4", size_bytes=7_186_474),
    )

    assert _size_check(at_edge).metrics["cap_hit"] is True
    assert _size_check(at_edge).status == "pass"
    assert _size_check(below_edge).metrics["cap_hit"] is False
    assert _size_check(below_edge).status == "pass"


def test_output_size_metrics_name_the_ratio_to_the_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The report carries every measured size fact, not only a verdict."""
    report = _run_clean_qc(
        monkeypatch,
        source=_info(path="/tmp/source.mp4", size_bytes=1000),
        output=_info(path="/tmp/output.mp4", size_bytes=1000),
    )

    check = _size_check(report)
    assert check.metrics == {
        "actual_size_bytes": 1000,
        "source_size_bytes": 1000,
        "max_output_bytes": DEFAULT_MAX_OUTPUT_BYTES,
        "max_output_bytes_source": "default",
        "limit_bytes": 2000,
        "ratio_to_source": 1.0,
        "cap_hit": False,
    }


@pytest.mark.parametrize("value", [0, -1, None, "1000", 1.5, True])
def test_output_size_limit_rejects_invalid_caps(value: object) -> None:
    """Every non-positive or non-integer cap raises instead of defaulting."""
    with pytest.raises(ValueError):
        output_size_limit(value, 1000)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [0, -1, None, "1000", 1.5, True])
def test_output_size_limit_rejects_invalid_source_sizes(value: object) -> None:
    """An unreadable source size raises instead of producing a limit."""
    with pytest.raises(ValueError):
        output_size_limit(50_000_000, value)  # type: ignore[arg-type]
