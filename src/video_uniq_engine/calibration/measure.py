"""Artifact measurements collected by the calibration stand."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.qc.faces import measure_faces
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.utils.ffmpeg import probe_media

__all__ = ["measure_artifacts"]

_PEAK_LIMIT_DBFS = -0.1
_SILENCE_LUFS = -50.0
_ScoreMeasure = Callable[..., float | None]


def measure_artifacts(source: Path, output: Path) -> dict[str, Any]:
    """Measure picture, face-preservation and audio metrics for one render."""
    source_info = probe_media(source)
    output_info = probe_media(output)
    scale = _comparison_scale(source_info, output_info)
    return {
        "source_duration_s": _safe_number(source_info.duration),
        "output_duration_s": _safe_number(output_info.duration),
        "output_size_bytes": _output_size_bytes(output, output_info),
        "output_video_bitrate_kbps": _bitrate_kbps(output_info.video_bit_rate_bps),
        "output_audio_bitrate_kbps": _bitrate_kbps(output_info.audio_bit_rate_bps),
        "ssim": _score_metric(
            metrics.measure_ssim,
            source,
            output,
            scale,
            "ssim_unavailable",
        ),
        "psnr": _score_metric(
            metrics.measure_psnr,
            source,
            output,
            scale,
            "psnr_unavailable",
        ),
        "vmaf": _vmaf_metric(source, output, scale),
        "faces": _json_safe(asdict(measure_faces(source, output))),
        "audio": _audio_metric(output_info, output),
    }


def _comparison_scale(
    source_info: MediaInfo,
    output_info: MediaInfo,
) -> tuple[int, int] | None:
    """Return an explicit scale when the output geometry differs."""
    if (source_info.display_width, source_info.display_height) == (
        output_info.display_width,
        output_info.display_height,
    ):
        return None
    return source_info.display_width, source_info.display_height


def _score_metric(
    measure: _ScoreMeasure,
    source: Path,
    output: Path,
    scale: tuple[int, int] | None,
    unavailable_reason: str,
) -> dict[str, Any]:
    """Run one optional comparison score and record skips with a reason."""
    try:
        value = measure(source, output, scale=scale)
    except EngineError as exc:
        return {"status": "skip", "reason": unavailable_reason, "detail": exc.message}
    if value is None:
        return {"status": "skip", "reason": unavailable_reason}
    if not math.isfinite(value):
        return {"status": "ok", "value": None, "infinite": True}
    return {"status": "ok", "value": round(value, 6)}


def _vmaf_metric(
    source: Path,
    output: Path,
    scale: tuple[int, int] | None,
) -> dict[str, Any]:
    """Measure VMAF only when libvmaf and its model are available."""
    if not metrics.vmaf_available():
        return {"status": "skip", "reason": "vmaf_unavailable"}
    try:
        value = metrics.measure_vmaf(source, output, scale=scale)
    except EngineError as exc:
        return {
            "status": "skip",
            "reason": "vmaf_model_unavailable",
            "detail": exc.message,
        }
    if value is None:
        return {"status": "skip", "reason": "vmaf_unavailable"}
    return {"status": "ok", "value": round(value, 6)}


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


def _json_safe(value: Any) -> Any:
    """Recursively make a dataclass dump JSON-safe and deterministically rounded."""
    if isinstance(value, float):
        return round(value, 6) if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value
