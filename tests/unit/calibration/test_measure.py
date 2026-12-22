"""Unit tests for artifact measurement skips, rounding and audio flags."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.calibration import measure as measure_module
from video_uniq_engine.calibration.measure import measure_artifacts
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.metrics import AudioMetrics


def _info(
    path: Path,
    *,
    audio: bool = True,
    video_bit_rate_bps: int = 4_000_000,
    audio_bit_rate_bps: int | None = 128_000,
    size_bytes: int = 12_345,
) -> MediaInfo:
    """Build a minimal probed media summary."""
    return MediaInfo(
        path=path,
        duration=3.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=3.0,
        audio_duration=3.0 if audio else None,
        video_streams=1,
        audio_streams=1 if audio else 0,
        other_streams=0,
        pix_fmt="yuv420p",
        audio_sample_rate=48000 if audio else None,
        audio_channels=2 if audio else None,
        audio_channel_layout="stereo" if audio else None,
        size_bytes=size_bytes,
        video_bit_rate_bps=video_bit_rate_bps,
        audio_bit_rate_bps=audio_bit_rate_bps if audio else None,
    )


def test_measure_artifacts_collects_timing_size_bitrate_and_audio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Duration, size, bitrate and audio flags come from the output artifact."""
    monkeypatch.setattr(measure_module, "probe_media", lambda path: _info(path))
    monkeypatch.setattr(
        metrics,
        "measure_audio",
        lambda path: AudioMetrics(integrated_lufs=-18.0, peak_dbfs=-0.05, rms_dbfs=-20.0),
    )

    result = measure_artifacts(Path("source.mp4"), Path("output.mp4"))

    assert result["source_duration_s"] == 3.0
    assert result["output_duration_s"] == 3.0
    assert result["output_video_bitrate_kbps"] == 4000.0
    assert result["output_audio_bitrate_kbps"] == 128.0
    assert result["output_size_bytes"] == 12_345
    assert result["audio"]["status"] == "ok"
    assert result["audio"]["clipping"] is True
    assert result["audio"]["silence"] is False
    assert set(result) == {
        "source_duration_s",
        "output_duration_s",
        "output_size_bytes",
        "output_video_bitrate_kbps",
        "output_audio_bitrate_kbps",
        "audio",
    }


def test_measure_artifacts_skips_audio_without_a_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A video-only output reports a reasoned audio skip."""
    output_info = _info(Path("out.mp4"), audio=False)
    monkeypatch.setattr(
        measure_module,
        "probe_media",
        lambda path: _info(path) if "source" in path.name else output_info,
    )

    result = measure_artifacts(Path("source.mp4"), Path("out.mp4"))

    assert result["audio"] == {"status": "skip", "reason": "no_audio_stream"}


def test_measure_artifacts_records_audio_errors_and_empty_metrics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Broken audio metrics are skipped and an all-none result has a reason."""
    monkeypatch.setattr(measure_module, "probe_media", lambda path: _info(path))

    def failing_audio(path: Path) -> AudioMetrics:
        raise EngineError("ffmpeg_failed", "no audio")

    monkeypatch.setattr(metrics, "measure_audio", failing_audio)
    failed = measure_artifacts(Path("source.mp4"), Path("output.mp4"))

    assert failed["audio"]["reason"] == "audio_measure_failed"
    assert failed["audio"]["detail"] == "no audio"

    monkeypatch.setattr(
        metrics,
        "measure_audio",
        lambda path: AudioMetrics(integrated_lufs=None, peak_dbfs=None, rms_dbfs=None),
    )
    empty = measure_artifacts(Path("source.mp4"), Path("output.mp4"))

    assert empty["audio"] == {"status": "skip", "reason": "audio_metrics_unavailable"}


def test_measure_artifacts_flags_silent_audio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Very low loudness, peak and RMS together mark the track silent."""
    monkeypatch.setattr(measure_module, "probe_media", lambda path: _info(path))
    monkeypatch.setattr(
        metrics,
        "measure_audio",
        lambda path: AudioMetrics(integrated_lufs=-60.0, peak_dbfs=-61.0, rms_dbfs=-62.0),
    )

    result = measure_artifacts(Path("source.mp4"), Path("output.mp4"))

    assert result["audio"]["silence"] is True
    assert result["audio"]["clipping"] is False


def test_measure_artifacts_prefers_actual_file_size_and_handles_missing_bitrates(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """File size comes from stat when the output exists; absent bitrates stay None."""
    output = tmp_path / "output.mp4"
    output.write_bytes(b"123456789")
    output_info = _info(
        output,
        video_bit_rate_bps=0,
        audio_bit_rate_bps=None,
        size_bytes=99,
    )
    monkeypatch.setattr(
        measure_module,
        "probe_media",
        lambda path: _info(path) if path != output else output_info,
    )

    result = measure_artifacts(Path("source.mp4"), output)

    assert result["output_size_bytes"] == 9
    assert result["output_video_bitrate_kbps"] is None
    assert result["output_audio_bitrate_kbps"] is None
