"""Unit tests for FFmpeg metric parsers and measurement wrappers."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.utils import ffmpeg


def _completed(stdout: bytes = b"", stderr: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    """Build a successful FFmpeg result."""
    return subprocess.CompletedProcess(args=["ffmpeg"], returncode=0, stdout=stdout, stderr=stderr)


@pytest.fixture(autouse=True)
def _clear_vmaf_cache() -> None:
    """Keep the module-level VMAF preflight cache from leaking between tests."""
    metrics.vmaf_available.cache_clear()
    yield
    metrics.vmaf_available.cache_clear()


def test_parse_blackdetect_pairs_start_and_end_on_one_line() -> None:
    """Real FFmpeg prints start, end and duration on one line."""
    log = (
        "[Parsed_blackdetect_0 @ 0x1] black_start:0 black_end:0.9 black_duration:0.9\n"
        "[Parsed_blackdetect_1 @ 0x1] black_start:2.0 black_end:2.5 black_duration:0.5\n"
    )

    assert metrics.parse_blackdetect(log) == ((0.0, 0.9), (2.0, 2.5))


def test_parse_blackdetect_uses_a_duration_event() -> None:
    """A start event followed by a duration event closes the interval."""
    log = "black_start:1.0 black_duration:0.4\n"

    assert metrics.parse_blackdetect(log) == ((1.0, 1.4),)


def test_parse_freezedetect_pairs_events_and_keeps_the_open_tail() -> None:
    """A frozen tail without an end event is still reported."""
    log = (
        "lavfi.freezedetect.freeze_start: 0.5\n"
        "lavfi.freezedetect.freeze_end: 1.5\n"
        "lavfi.freezedetect.freeze_start: 3.0\n"
    )

    assert metrics.parse_freezedetect(log) == ((0.5, 1.5), (3.0, None))


def test_parse_cropdetect_keeps_the_last_box() -> None:
    """Cropdetect repeats its box per frame; the last one is the final scene."""
    log = (
        "x1:0 x2:319 y1:0 y2:239 w:320 h:240 x:0 y:0 crop=320:240:0:0\n"
        "x1:2 x2:317 y1:2 y2:205 w:316 h:204 x:2 y:2 crop=316:204:2:2\n"
    )

    assert metrics.parse_cropdetect(log) == (316, 204, 2, 2)


def test_parse_cropdetect_keeps_a_negative_tiny_frame_box() -> None:
    """A negative box is still parsed so the check can reject it explicitly."""
    assert metrics.parse_cropdetect("crop=-62:-62:64:64") == (-62, -62, 64, 64)


def test_parse_signalstats_collects_frame_series() -> None:
    """YAVG and YDIF metadata lines become aligned tuples."""
    stdout = (
        "frame:0 lavfi.signalstats.YAVG=10.5 lavfi.signalstats.YDIF=0.0\n"
        "frame:1 lavfi.signalstats.YAVG=12.0 lavfi.signalstats.YDIF=2.5\n"
    )

    stats = metrics.parse_signalstats(stdout)

    assert stats.yavg == (10.5, 12.0)
    assert stats.ydif == (0.0, 2.5)
    assert stats.p95_ydif == 2.5


def test_parse_comparison_scores() -> None:
    """SSIM, PSNR and VMAF keep their conventional log formats."""
    assert metrics.parse_ssim("SSIM Y:0.9 All:0.987 (18.0)") == 0.987
    assert metrics.parse_psnr("PSNR y:40 average:42.5 min:35") == 42.5
    assert metrics.parse_psnr("PSNR average:inf min:inf") == float("inf")
    assert metrics.parse_vmaf("VMAF score: 95.25") == 95.25
    assert metrics.parse_ssim("no score") is None


def test_parse_audio_metrics_uses_last_summary_values() -> None:
    """FFmpeg repeats summary blocks; the last one is the overall result."""
    stderr = (
        "I: -30.0 LUFS\nPeak: -2.0 dBFS\n"
        "I: -23.0 LUFS\nPeak: -1.5 dBFS\n"
        "Peak level dB: -1.0\nRMS level dB: -20.0\n"
    )

    assert metrics.parse_ebur128(stderr) == (-23.0, -1.5)
    assert metrics.parse_astats(stderr) == (-1.0, -20.0)


def test_percentile_uses_nearest_rank() -> None:
    """The percentile never interpolates and handles an empty sample."""
    assert metrics.percentile((), 95.0) == 0.0
    assert metrics.percentile((1.0, 2.0, 3.0, 4.0), 95.0) == 4.0
    assert metrics.percentile((1.0, 2.0, 3.0, 4.0), 50.0) == 2.0


def test_measure_video_runs_one_decode_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    """Black, freeze, crop and luma metrics share one FFmpeg invocation."""
    calls: list[list[str]] = []

    def fake(args: list[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(args)
        return _completed(
            stdout=b"lavfi.signalstats.YAVG=10\nlavfi.signalstats.YDIF=2\n",
            stderr=b"black_start:0 black_end:1 black_duration:1\n",
        )

    monkeypatch.setattr(ffmpeg, "run_ffmpeg", fake)
    measured = metrics.measure_video(Path("output.mp4"))

    assert len(calls) == 1
    joined = " ".join(calls[0])
    assert metrics.BLACKDETECT in joined
    assert metrics.FREEZEDETECT in joined
    assert metrics.CROPDETECT in joined
    assert measured.black == ((0.0, 1.0),)
    assert measured.stats.yavg == (10.0,)


def test_measure_audio_falls_back_to_the_astats_peak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A short clip without a true-peak line still gets an astats peak."""
    stderr = b"I: -70.0 LUFS\nPeak level dB: -3.0\nRMS level dB: -20.0\n"
    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: _completed(stderr=stderr))

    measured = metrics.measure_audio(Path("output.mp4"))

    assert measured.integrated_lufs == -70.0
    assert measured.peak_dbfs == -3.0
    assert measured.rms_dbfs == -20.0


def test_measure_ssim_scales_both_inputs_when_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A geometry change is aligned explicitly on both comparison inputs."""
    calls: list[list[str]] = []

    def fake(args: list[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(args)
        return _completed(stderr=b"All:0.98")

    monkeypatch.setattr(ffmpeg, "run_ffmpeg", fake)

    assert metrics.measure_ssim(Path("source.mp4"), Path("output.mp4"), scale=(320, 240)) == 0.98
    graph = calls[0][calls[0].index("-lavfi") + 1]
    assert graph.count("scale=320:240") == 2


def test_vmaf_available_requires_the_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing filter is a clean preflight failure, not an exception."""
    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: _completed(stdout=b"other filters"))

    assert metrics.vmaf_available() is False


def test_vmaf_available_survives_a_preflight_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A broken FFmpeg build turns into an unavailable optional metric."""

    def fail(args: list[str]) -> subprocess.CompletedProcess[bytes]:
        raise EngineError("ffmpeg_failed", "broken")

    monkeypatch.setattr(ffmpeg, "run_ffmpeg", fail)

    assert metrics.vmaf_available() is False


def test_vmaf_available_checks_for_a_loadable_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """The filter list alone is not enough; the help must expose a model."""
    calls: list[list[str]] = []
    responses = {
        "-filters": _completed(
            stdout=b" .. libvmaf           VV->V      Calculate the VMAF between two streams.\n"
        ),
        "-h": _completed(stdout=b"model path"),
    }

    def fake(args: list[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(args)
        return responses[args[2]]

    monkeypatch.setattr(ffmpeg, "run_ffmpeg", fake)

    assert metrics.vmaf_available() is True
    assert calls[-1] == ["-v", "error", "-h", "filter=libvmaf"]


def test_vmaf_available_rejects_the_motion_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    """``vmafmotion`` is a different filter and must not satisfy the preflight."""
    responses = {
        "-filters": _completed(
            stdout=b" .. vmafmotion        V->V       Calculate the VMAF Motion score.\n"
        ),
        "-h": _completed(stdout=b"model path"),
    }

    monkeypatch.setattr(ffmpeg, "run_ffmpeg", lambda args: responses[args[2]])

    assert metrics.vmaf_available() is False


def test_measure_vmaf_uses_libvmaf_with_the_distorted_stream_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real filter name and input order are part of the measurement contract."""
    calls: list[list[str]] = []

    def fake(args: list[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(args)
        return _completed(stderr=b"VMAF score: 97.429")

    monkeypatch.setattr(ffmpeg, "run_ffmpeg", fake)

    assert metrics.measure_vmaf(Path("source.mp4"), Path("output.mp4")) == 97.429
    graph = calls[0][calls[0].index("-lavfi") + 1]
    assert graph.endswith("[dist][ref]libvmaf")
    assert "[0:v]setpts=PTS-STARTPTS[ref]" in graph
    assert "[1:v]setpts=PTS-STARTPTS[dist]" in graph
