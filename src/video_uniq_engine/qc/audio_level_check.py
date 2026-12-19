"""Audio level, unexpected silence and clipping check."""

from __future__ import annotations

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import QcCheck

__all__ = ["audio_level_check"]

_MetricValue = float | int | str | bool | None


def audio_level_check(
    output: MediaInfo,
    profile: QcProfile,
    source: MediaInfo | None = None,
) -> QcCheck:
    """Check unexpected silence, lost audio and clipping on the output stream.

    Silence is accepted only when the source audio is also silent or the
    effect explicitly declared a silent result. When a source is supplied, an
    audible source may not lose its audio stream or turn silent.
    """
    expect = profile.expect or QcExpectations()
    if not output.has_audio:
        return _missing_audio_result(profile, source)
    if expect.no_audio:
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
    if _is_silent(measured, profile.audio_silence_lufs) and not _silence_allowed(
        profile,
        expect,
        source,
    ):
        return _audio_result(False, "unexpected silence in the output audio", values)
    if _clips(measured, profile, expect):
        return _audio_result(False, "output audio clips above the technical peak limit", values)
    return _audio_result(
        True,
        "audio level, silence and clipping stay inside technical limits",
        values,
    )


def _missing_audio_result(profile: QcProfile, source: MediaInfo | None) -> QcCheck:
    """Report a dropped stream as failure for an audible source or as a skip."""
    expect = profile.expect or QcExpectations()
    expected_absent = expect.no_audio or profile.audio == "drop"
    if not expected_absent and source is not None and source.has_audio:
        return QcCheck(
            name="audio_level",
            status="fail",
            details="the output audio stream is missing for an audible source",
        )
    reason = "no_audio_expected" if expected_absent else "no_audio_stream"
    return QcCheck(
        name="audio_level",
        status="skip",
        reason=reason,
        details="there is no audio stream to measure",
    )


def _silence_allowed(
    profile: QcProfile,
    expect: QcExpectations,
    source: MediaInfo | None,
) -> bool:
    """Return whether a silent output matches a silent source or declaration."""
    if expect.audio_silence:
        return True
    if source is None or not source.has_audio:
        return False
    try:
        source_measured = metrics.measure_audio(source.path)
    except EngineError:
        return False
    return _is_silent(source_measured, profile.audio_silence_lufs)


def _clips(measured: metrics.AudioMetrics, profile: QcProfile, expect: QcExpectations) -> bool:
    """Return whether the output exceeds the technical peak limit."""
    return (
        measured.peak_dbfs is not None
        and measured.peak_dbfs > profile.audio_peak_dbfs
        and not expect.audio_clipping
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
