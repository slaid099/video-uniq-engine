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
from video_uniq_engine.schemas.qc.metrics import FaceMetrics
from video_uniq_engine.schemas.qc.models import (
    Geometry,
    OutputColor,
    QcExpectations,
    QcProfile,
    SolidWindow,
)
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
    video_streams: int = 1,
    audio_streams: int = 1,
    other_streams: int = 0,
    pix_fmt: str | None = None,
    color_range: str | None = None,
    colorspace: str | None = None,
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


def test_map_output_time_requires_segments() -> None:
    """An empty segment map cannot be mapped."""
    with pytest.raises(ValueError):
        frames.map_output_time_to_source(1.0, [])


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
    """Make every always-on objective guard return deterministic pass values."""
    video = metrics.VideoMetrics(
        black=(),
        freeze=(),
        crop=(320, 240, 0, 0),
        stats=metrics.SignalStats(yavg=(100.0,) * 4, ydif=(1.0,) * 4),
    )
    faces = FaceMetrics(
        status="ok",
        reason=None,
        no_faces=False,
        error=None,
        frames_compared=3,
        source_faces=3,
        output_faces=3,
        source_mean_confidence=1.0,
        output_mean_confidence=1.0,
        matched_regions=3,
        crop_ssim_mean=0.95,
        crop_ssim_min=0.9,
        crop_psnr_mean=30.0,
        crop_psnr_min=28.0,
    )
    monkeypatch.setattr(metrics, "measure_video", lambda path: video)
    monkeypatch.setattr(
        metrics, "measure_audio", lambda path: metrics.AudioMetrics(-20.0, -1.0, -15.0)
    )
    monkeypatch.setattr(metrics, "measure_ssim", lambda *args, **kwargs: 0.985)
    monkeypatch.setattr(metrics, "measure_psnr", lambda *args, **kwargs: 40.0)
    monkeypatch.setattr(metrics, "measure_vmaf", lambda *args, **kwargs: 99.0)
    monkeypatch.setattr(metrics, "vmaf_available", lambda: True)
    monkeypatch.setattr(metrics, "measure_faces", lambda *args, **kwargs: faces)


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
    )


def test_clean_render_passes_qc(monkeypatch: pytest.MonkeyPatch) -> None:
    """A matching render passes every check, including the always-on guard."""
    report = _run_clean_qc(monkeypatch)

    assert report.passed is True
    assert all(check.status == "pass" for check in report.checks)
    assert {"audio_level", "face_preservation", "psnr", "ssim", "vmaf"} <= {
        check.name for check in report.checks
    }
    face = next(check for check in report.checks if check.name == "face_preservation")
    assert face.metrics["matched_regions"] == 3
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


def test_qc_fails_on_duration_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    """A duration outside the tolerance fails QC."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(path="/tmp/output.mp4", duration=2.5, video_duration=2.5),
    )

    assert report.passed is False
    assert _status(report, "duration") == "fail"


def test_qc_honors_the_declared_expectation_duration() -> None:
    """``expect.duration`` is a real contract, not manifest decoration."""
    check = checks._duration_check(
        _info(path="/tmp/output.mp4", duration=2.0),
        2.0,
        QcProfile(expect=QcExpectations(duration=3.0)),
    )

    assert check.status == "fail"


def test_qc_fails_on_audio_video_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Audio and video streams must end within the tolerance."""
    report = _run_clean_qc(
        monkeypatch,
        output=_info(
            path="/tmp/output.mp4",
            video_duration=2.0,
            audio_duration=2.6,
        ),
    )

    assert report.passed is False
    assert _status(report, "av_duration") == "fail"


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


def test_qc_fails_on_frame_size_and_rate_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Geometry and effective frame rate must survive the render."""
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
    assert _status(report, "frame_rate") == "fail"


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


def test_qc_frame_rate_falls_back_to_average_when_nominal_is_guessed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The average still fails a real rate change behind a guessed nominal rate."""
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

    assert report.passed is False
    assert _status(report, "frame_rate") == "fail"


def test_qc_frame_rate_rejects_resampling_outside_the_planned_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 25 fps CFR output still fails when the plan requires 60 fps."""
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

    assert report.passed is False
    assert _status(report, "frame_rate") == "fail"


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
    assert report.suspicious_timestamps == (0.5,)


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
    output_frames = np.concatenate([_ordinary(3), _frames((0, 0, 0), 2)])
    report = _run_clean_qc(
        monkeypatch,
        source_frames=_ordinary(5),
        output_frames=output_frames,
        qc_profile=QcProfile(intentional_solid_windows=(SolidWindow(start=0.7, end=0.8),)),
    )

    assert report.passed is False
    assert _status(report, "uniform_frames") == "fail"
    assert report.suspicious_timestamps == (1.5,)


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


def test_unmatched_source_frames_are_a_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Frames without a reliable source position downgrade to a warning."""
    report = _run_clean_qc(
        monkeypatch,
        source_frames=_ordinary(1),
        output_frames=_frames((0, 255, 0), 4),
    )

    assert report.passed is True
    assert _status(report, "uniform_frames") == "warn"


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
