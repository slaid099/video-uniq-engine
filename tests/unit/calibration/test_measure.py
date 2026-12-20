"""Unit tests for artifact measurement skips, rounding and audio flags."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from video_uniq_engine.calibration import measure as measure_module
from video_uniq_engine.calibration.measure import measure_artifacts
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.metrics import AudioMetrics, FaceMetrics


def _info(
    path: Path,
    *,
    width: int = 320,
    height: int = 240,
    audio: bool = True,
    video_bit_rate_bps: int = 4_000_000,
    audio_bit_rate_bps: int | None = 128_000,
    size_bytes: int = 12_345,
) -> MediaInfo:
    """Build a minimal probed media summary."""
    return MediaInfo(
        path=path,
        duration=3.0,
        width=width,
        height=height,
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


def _face_skip() -> FaceMetrics:
    """Build a no-faces face metric for measurement tests."""
    return FaceMetrics(
        status="skip",
        reason="no_faces",
        no_faces=True,
        error=None,
        frames_compared=1,
        source_faces=0,
        output_faces=0,
        source_mean_confidence=None,
        output_mean_confidence=None,
        matched_regions=0,
        crop_ssim_mean=None,
        crop_ssim_min=None,
        crop_psnr_mean=None,
        crop_psnr_min=None,
    )


def test_measure_artifacts_collects_scores_and_audio(monkeypatch: pytest.MonkeyPatch) -> None:
    """All metrics are measured with explicit scales when geometry changes."""
    monkeypatch.setattr(measure_module, "probe_media", lambda path: _info(path))
    monkeypatch.setattr(measure_module, "measure_faces", lambda source, output: _face_skip())
    monkeypatch.setattr(metrics, "measure_ssim", lambda s, o, scale=None: 0.95)
    monkeypatch.setattr(metrics, "measure_psnr", lambda s, o, scale=None: math.inf)
    monkeypatch.setattr(metrics, "vmaf_available", lambda: True)
    monkeypatch.setattr(metrics, "measure_vmaf", lambda s, o, scale=None: 88.5)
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
    assert result["ssim"] == {"status": "ok", "value": 0.95}
    assert result["psnr"] == {"status": "ok", "value": None, "infinite": True}
    assert result["vmaf"] == {"status": "ok", "value": 88.5}
    assert result["faces"]["reason"] == "no_faces"
    assert result["audio"]["status"] == "ok"
    assert result["audio"]["clipping"] is True
    assert result["audio"]["silence"] is False


def test_measure_artifacts_skips_vmaf_audio_and_handles_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unavailable VMAF, silent/absent audio and metric errors carry reasons."""
    output_info = _info(Path("out.mp4"), audio=False)
    monkeypatch.setattr(
        measure_module,
        "probe_media",
        lambda path: _info(path, width=320, height=240) if "source" in path.name else output_info,
    )
    monkeypatch.setattr(measure_module, "measure_faces", lambda source, output: _face_skip())
    monkeypatch.setattr(metrics, "measure_ssim", lambda s, o, scale=None: None)
    monkeypatch.setattr(metrics, "measure_psnr", lambda s, o, scale=None: 41.0)
    monkeypatch.setattr(metrics, "vmaf_available", lambda: False)

    result = measure_artifacts(Path("source.mp4"), Path("out.mp4"))

    assert result["ssim"] == {"status": "skip", "reason": "ssim_unavailable"}
    assert result["psnr"]["value"] == 41.0
    assert result["vmaf"] == {"status": "skip", "reason": "vmaf_unavailable"}
    assert result["audio"] == {"status": "skip", "reason": "no_audio_stream"}


def test_measure_artifacts_records_engine_errors_and_silent_audio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Engine errors in score/audio passes become reasoned skips; silence is flagged."""

    def failing_ssim(source: Path, output: Path, *, scale: object = None) -> float | None:
        raise EngineError("ffmpeg_failed", "broken ssim")

    monkeypatch.setattr(measure_module, "probe_media", lambda path: _info(path))
    monkeypatch.setattr(measure_module, "measure_faces", lambda source, output: _face_skip())
    monkeypatch.setattr(metrics, "measure_ssim", failing_ssim)
    monkeypatch.setattr(metrics, "measure_psnr", lambda s, o, scale=None: 39.0)
    monkeypatch.setattr(metrics, "vmaf_available", lambda: True)

    def failing_vmaf(source: Path, output: Path, *, scale: object = None) -> float | None:
        raise EngineError("ffmpeg_failed", "libvmaf model missing")

    monkeypatch.setattr(metrics, "measure_vmaf", failing_vmaf)
    monkeypatch.setattr(
        metrics,
        "measure_audio",
        lambda path: AudioMetrics(integrated_lufs=-60.0, peak_dbfs=-61.0, rms_dbfs=-62.0),
    )

    result = measure_artifacts(Path("source.mp4"), Path("output.mp4"))

    assert result["ssim"]["reason"] == "ssim_unavailable"
    assert "broken ssim" in result["ssim"]["detail"]
    assert result["vmaf"]["reason"] == "vmaf_model_unavailable"
    assert "libvmaf model missing" in result["vmaf"]["detail"]
    assert result["audio"]["silence"] is True


def test_measure_artifacts_handles_audio_errors_and_empty_audio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Broken audio metrics are skipped and an all-none result has a reason."""
    monkeypatch.setattr(measure_module, "probe_media", lambda path: _info(path))
    monkeypatch.setattr(measure_module, "measure_faces", lambda source, output: _face_skip())
    monkeypatch.setattr(metrics, "measure_ssim", lambda s, o, scale=None: 0.9)
    monkeypatch.setattr(metrics, "measure_psnr", lambda s, o, scale=None: 40.0)
    monkeypatch.setattr(metrics, "vmaf_available", lambda: True)
    monkeypatch.setattr(metrics, "measure_vmaf", lambda s, o, scale=None: None)

    def failing_audio(path: Path) -> AudioMetrics:
        raise EngineError("ffmpeg_failed", "no audio")

    monkeypatch.setattr(metrics, "measure_audio", failing_audio)
    failed = measure_artifacts(Path("source.mp4"), Path("output.mp4"))
    assert failed["vmaf"] == {"status": "skip", "reason": "vmaf_unavailable"}
    assert failed["audio"]["reason"] == "audio_measure_failed"

    monkeypatch.setattr(
        metrics,
        "measure_audio",
        lambda path: AudioMetrics(integrated_lufs=None, peak_dbfs=None, rms_dbfs=None),
    )
    empty = measure_artifacts(Path("source.mp4"), Path("output.mp4"))
    assert empty["audio"] == {"status": "skip", "reason": "audio_metrics_unavailable"}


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
    monkeypatch.setattr(measure_module, "measure_faces", lambda source, output: _face_skip())
    monkeypatch.setattr(metrics, "measure_ssim", lambda s, o, scale=None: 0.9)
    monkeypatch.setattr(metrics, "measure_psnr", lambda s, o, scale=None: 40.0)
    monkeypatch.setattr(metrics, "vmaf_available", lambda: False)

    result = measure_artifacts(Path("source.mp4"), output)

    assert result["output_size_bytes"] == 9
    assert result["output_video_bitrate_kbps"] is None
    assert result["output_audio_bitrate_kbps"] is None
