"""Artifact measurements collected by the calibration stand."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.utils.ffmpeg import probe_media

__all__ = ["measure_artifacts"]

_PEAK_LIMIT_DBFS = -0.1
_SILENCE_LUFS = -50.0


def measure_artifacts(source: Path, output: Path) -> dict[str, Any]:
    """Measure duration, size, bitrate and audio metrics for one render."""
    source_info = probe_media(source)
    output_info = probe_media(output)
    return {
        "source_duration_s": _safe_number(source_info.duration),
        "output_duration_s": _safe_number(output_info.duration),
        "output_size_bytes": _output_size_bytes(output, output_info),
        "output_video_bitrate_kbps": _bitrate_kbps(output_info.video_bit_rate_bps),
        "output_audio_bitrate_kbps": _bitrate_kbps(output_info.audio_bit_rate_bps),
        "audio": _audio_metric(output_info, output),
    }


def _audio_metric(output_info: MediaInfo, output: Path) -> dict[str, Any]:
    """Measure loudness, peak, clipping and silence of the output audio."""
    if not output_info.has_audio:
        return {"status": "skip", "reason": "no_audio_stream"}
    try:
        measured = metrics.measure_audio(output)
    except EngineError as exc:
        return {
            "status": "skip",
            "reason": "audio_measure_failed",
            "detail": exc.message,
        }
    if (
        measured.integrated_lufs is None
        and measured.peak_dbfs is None
        and measured.rms_dbfs is None
    ):
        return {"status": "skip", "reason": "audio_metrics_unavailable"}
    peak = measured.peak_dbfs
    return {
        "status": "ok",
        "integrated_lufs": _safe_number(measured.integrated_lufs),
        "peak_dbfs": _safe_number(peak),
        "rms_dbfs": _safe_number(measured.rms_dbfs),
        "clipping": peak is not None and peak > _PEAK_LIMIT_DBFS,
        "silence": _is_silent(
            measured.integrated_lufs,
            measured.peak_dbfs,
            measured.rms_dbfs,
        ),
    }


def _is_silent(
    integrated_lufs: float | None,
    peak_dbfs: float | None,
    rms_dbfs: float | None,
) -> bool:
    """Treat audio as silent when loudness, peak and RMS all agree."""
    if integrated_lufs is None or integrated_lufs >= _SILENCE_LUFS:
        return False
    levels = [value for value in (peak_dbfs, rms_dbfs) if value is not None]
    return all(value < _SILENCE_LUFS for value in levels)


def _output_size_bytes(output: Path, output_info: MediaInfo) -> int | None:
    """Return the rendered file size from the filesystem or FFprobe."""
    if output.is_file():
        return output.stat().st_size
    return output_info.size_bytes


def _bitrate_kbps(bits_per_second: int | None) -> float | None:
    """Convert a probed stream bit rate from bits/s to kbit/s."""
    if bits_per_second is None or bits_per_second <= 0:
        return None
    return round(bits_per_second / 1000.0, 3)


def _safe_number(value: float | None) -> float | None:
    """Round a finite metric and serialize non-finite values as ``None``."""
    if value is None or not math.isfinite(value):
        return None
    return round(value, 6)
