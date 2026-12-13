"""Audio level, unexpected silence and clipping check."""

from __future__ import annotations

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import QcCheck

__all__ = ["audio_level_check"]

_MetricValue = float | int | str | bool | None


def audio_level_check(output: MediaInfo, profile: QcProfile) -> QcCheck:
    """Check unexpected silence and clipping on the output audio stream."""
    assert profile.expect is not None
    if not output.has_audio:
        return _no_audio_check(profile)
    if profile.expect.no_audio:
        return QcCheck(
            name="audio_level",
            status="fail",
            details="declared silent output still carries audio",
        )
    try:
        measured = metrics.measure_audio(output.path)
    except EngineError as exc:
        return QcCheck(
            name="audio_level",
            status="fail",
            details=f"measurement failed: {exc.message}",
        )
    values = _audio_values(measured, profile)
    if measured.integrated_lufs is None and measured.peak_dbfs is None:
        return QcCheck(
            name="audio_level",
            status="skip",
            reason="audio_metrics_unavailable",
            details="no loudness or peak value was reported",
            metrics=values,
        )
    silent = _is_silent(measured, profile.audio_silence_lufs)
    clipped = (
        measured.peak_dbfs is not None
        and measured.peak_dbfs > profile.audio_peak_dbfs
        and not profile.expect.audio_clipping
    )
    if silent and not profile.expect.audio_silence:
        return _audio_result(False, "unexpected silence in the output audio", values)
    if clipped:
        return _audio_result(
            False,
            "output audio clips above the technical peak limit",
            values,
        )
    return _audio_result(
        True,
        "audio level, silence and clipping stay inside technical limits",
        values,
    )


def _no_audio_check(profile: QcProfile) -> QcCheck:
    """Report a missing audio stream with its machine-readable reason."""
    assert profile.expect is not None
    reason = (
        "no_audio_expected"
        if profile.expect.no_audio or profile.audio == "drop"
        else "no_audio_stream"
    )
    return QcCheck(
        name="audio_level",
        status="skip",
        reason=reason,
        details="there is no audio stream to measure",
    )


def _audio_values(measured: metrics.AudioMetrics, profile: QcProfile) -> dict[str, _MetricValue]:
    """Describe measured audio metrics and their configured limits."""
    return {
        "integrated_lufs": measured.integrated_lufs,
        "peak_dbfs": measured.peak_dbfs,
        "rms_dbfs": measured.rms_dbfs,
        "silence_lufs": profile.audio_silence_lufs,
        "peak_limit_dbfs": profile.audio_peak_dbfs,
    }


def _audio_result(
    ok: bool,
    details: str,
    values: dict[str, _MetricValue],
) -> QcCheck:
    """Build the final audio-level check."""
    return QcCheck(
        name="audio_level",
        status="pass" if ok else "fail",
        details=details,
        metrics=values,
    )


def _is_silent(measured: metrics.AudioMetrics, threshold: float) -> bool:
    """Treat a stream as silent only when loudness, peak and RMS all agree."""
    if measured.integrated_lufs is None or measured.integrated_lufs >= threshold:
        return False
    levels = [value for value in (measured.peak_dbfs, measured.rms_dbfs) if value is not None]
    return all(value < threshold for value in levels)
