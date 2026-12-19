"""Unit tests for objective metric checks and their skip/fail boundaries."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry, QcExpectations, QcProfile, SolidWindow


def _info(
    *,
    path: str = "/tmp/output.mp4",
    duration: float = 2.0,
    width: int = 320,
    height: int = 240,
    fps: float = 30.0,
    audio_streams: int = 1,
) -> MediaInfo:
    """Build media info with deterministic defaults."""
    return MediaInfo(
        path=Path(path),
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        nominal_fps=fps,
        video_duration=duration,
        audio_duration=duration if audio_streams else None,
        video_streams=1,
        audio_streams=audio_streams,
        other_streams=0,
    )


def _profile(expect: QcExpectations | None = None, **overrides: object) -> QcProfile:
    """Build a QC profile with explicit metric expectations."""
    return QcProfile(expect=expect or QcExpectations(), **overrides)


def _video(
    *,
    black: tuple[tuple[float, float], ...] = (),
    freeze: tuple[tuple[float, float | None], ...] = (),
    crop: tuple[int, int, int, int] | None = (320, 240, 0, 0),
    ydif: tuple[float, ...] = (1.0, 1.0, 1.0),
) -> metrics.VideoMetrics:
    """Build measured video metrics without running FFmpeg."""
    return metrics.VideoMetrics(
        black=black,
        freeze=freeze,
        crop=crop,
        stats=metrics.SignalStats(yavg=(100.0,) * len(ydif), ydif=ydif),
    )


def test_audio_short_clip_is_not_silent(monkeypatch: pytest.MonkeyPatch) -> None:
    """A low integrated loudness with a healthy peak is a short clip, not silence."""
    measured = metrics.AudioMetrics(integrated_lufs=-70.0, peak_dbfs=-16.4, rms_dbfs=-20.0)
    monkeypatch.setattr(metrics, "measure_audio", lambda path: measured)

    check = metric_checks.audio_level_check(_info(), _profile())

    assert check.status == "pass"


def test_audio_true_silence_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Integrated, peak and RMS must all agree before calling audio silent."""
    measured = metrics.AudioMetrics(integrated_lufs=-70.0, peak_dbfs=-70.0, rms_dbfs=-70.0)
    monkeypatch.setattr(metrics, "measure_audio", lambda path: measured)

    assert metric_checks.audio_level_check(_info(), _profile()).status == "fail"


def test_audio_missing_stream_skips_with_reason() -> None:
    """A missing stream is a reasoned skip unless silence was declared required."""
    check = metric_checks.audio_level_check(_info(audio_streams=0), _profile())

    assert check.status == "skip"
    assert check.reason == "no_audio_stream"


def test_audio_declared_silent_output_rejects_a_stream() -> None:
    """A plan that declares no audio must not keep an audio stream."""
    check = metric_checks.audio_level_check(
        _info(),
        _profile(QcExpectations(no_audio=True)),
    )

    assert check.status == "fail"


def test_audio_declared_silence_allows_only_silence(monkeypatch: pytest.MonkeyPatch) -> None:
    """An explicit audio-silence allowance keeps the clipping guard active."""
    measured = metrics.AudioMetrics(-70.0, -70.0, -70.0)
    monkeypatch.setattr(metrics, "measure_audio", lambda path: measured)

    allowed = metric_checks.audio_level_check(
        _info(),
        _profile(QcExpectations(audio_silence=True)),
    )
    clipped_measured = metrics.AudioMetrics(-70.0, 0.5, -20.0)
    monkeypatch.setattr(metrics, "measure_audio", lambda path: clipped_measured)
    clipped = metric_checks.audio_level_check(
        _info(),
        _profile(QcExpectations(audio_silence=True)),
    )

    assert allowed.status == "pass"
    assert clipped.status == "fail"
    assert "clips" in clipped.details


def test_audio_silent_output_fails_for_an_audible_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A lost/silent track may stay silent only when the source was silent too."""
    audible = metrics.AudioMetrics(-18.0, -1.0, -15.0)
    silent = metrics.AudioMetrics(-70.0, -70.0, -70.0)
    source = _info(path="/tmp/source.mp4")
    output = _info(path="/tmp/output.mp4")
    monkeypatch.setattr(
        metrics,
        "measure_audio",
        lambda path: silent if path == output.path else audible,
    )

    check = metric_checks.audio_level_check(output, _profile(), source)

    assert check.status == "fail"
    assert "silence" in check.details


def test_audio_silent_output_passes_for_a_silent_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A digital-silence source keeps its declared silent result."""
    silent = metrics.AudioMetrics(-70.0, -70.0, -70.0)
    source = _info(path="/tmp/source.mp4")
    output = _info(path="/tmp/output.mp4")
    monkeypatch.setattr(metrics, "measure_audio", lambda path: silent)

    check = metric_checks.audio_level_check(output, _profile(), source)

    assert check.status == "pass"


def test_audio_lost_stream_fails_for_an_audible_source() -> None:
    """Dropping an audible stream fails the audio guard rather than skipping."""
    source = _info(path="/tmp/source.mp4")
    output = _info(path="/tmp/output.mp4", audio_streams=0)

    check = metric_checks.audio_level_check(output, _profile(), source)

    assert check.status == "fail"
    assert "audio" in check.details
    assert "missing" in check.details


def test_freeze_skips_a_static_source() -> None:
    """A frozen output is only a failure when the source itself was moving."""
    video = _video(freeze=((0.0, 2.0),))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(0.1,))

    check = metric_checks.freeze_check(video, source_stats, _profile())

    assert check.status == "skip"
    assert check.reason == "static_source"


def test_freeze_fails_on_weak_motion_small_frame_source() -> None:
    """Sparse tiny-frame motion just above one level is still real motion."""
    video = _video(freeze=((0.0, 0.5),))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(1.01172,))

    check = metric_checks.freeze_check(video, source_stats, _profile())

    assert check.status == "fail"
    assert check.metrics["source_ydif_p95"] == pytest.approx(1.01172)


def test_freeze_fails_when_the_source_moved() -> None:
    """A frozen interval on a moving source blocks the render."""
    video = _video(freeze=((0.0, 2.0),))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(5.0,))

    assert metric_checks.freeze_check(video, source_stats, _profile()).status == "fail"


def test_flicker_fails_on_new_brightness_alternation() -> None:
    """Strong alternating luma differences absent from the source are flicker."""
    video = _video(ydif=(0.0, 20.0, 0.0, 20.0, 0.0, 20.0))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(1.0, 1.0, 1.0))

    assert metric_checks.flicker_check(video, source_stats, _profile()).status == "fail"


def test_flicker_fails_on_sustained_frame_changes() -> None:
    """Random per-frame brightness changes are flicker without alternation."""
    video = _video(ydif=(60.0, 61.0, 59.0, 60.0))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(1.0, 1.0, 1.0))

    assert metric_checks.flicker_check(video, source_stats, _profile()).status == "fail"


def test_flicker_is_declared_by_the_effect() -> None:
    """A flicker effect marks its own output as intentional."""
    video = _video(ydif=(0.0, 20.0, 0.0, 20.0))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(1.0, 1.0))

    check = metric_checks.flicker_check(
        video,
        source_stats,
        _profile(QcExpectations(flicker=True)),
    )

    assert check.status == "pass"


def test_flicker_inherited_from_the_source_is_not_flagged() -> None:
    """The source-relative guard keeps pre-existing flicker from failing QC."""
    video = _video(ydif=(0.0, 20.0, 0.0, 20.0))
    source_stats = metrics.SignalStats(yavg=(10.0,), ydif=(0.0, 20.0, 0.0, 20.0))

    assert metric_checks.flicker_check(video, source_stats, _profile()).status == "pass"


def test_declared_black_frames_are_not_flagged() -> None:
    """An effect may declare that black output frames are its own result."""
    check = metric_checks.black_check(
        _info(),
        _info(),
        _video(black=((0.0, 2.0),)),
        _video(),
        _profile(QcExpectations(black_frames=True)),
    )

    assert check.status == "pass"
    assert check.metrics["black_frames_declared"] is True


def test_black_check_skips_a_tiny_frame() -> None:
    """A frame below the edge-scan limit is a reasoned skip."""
    check = metric_checks.black_check(
        _info(width=8, height=8),
        _info(width=8, height=8),
        _video(),
        _video(),
        _profile(),
    )

    assert check.status == "skip"
    assert check.reason == "frame_too_small"


def test_declared_solid_window_masks_the_sampled_timestamp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 2 fps sample sits at the middle of its interval, not at its start."""
    ordinary = np.full((3, frames.SAMPLE_SIZE, frames.SAMPLE_SIZE, 3), 128, dtype=np.uint8)
    with_black_flash = ordinary.copy()
    with_black_flash[1] = 0

    def sample(path: Path) -> NDArray[np.uint8]:
        return with_black_flash if path == Path("/tmp/output.mp4") else ordinary

    monkeypatch.setattr(frames, "sample_frames", sample)
    check = metric_checks.black_check(
        _info(path="/tmp/source.mp4"),
        _info(),
        _video(),
        _video(),
        _profile(
            QcExpectations(),
            intentional_solid_windows=(SolidWindow(start=0.7, end=0.8),),
        ),
    )

    assert check.status == "pass"
    assert check.metrics["black_frame_frames"] == 0


def test_crop_check_skips_a_tiny_frame() -> None:
    """Cropdetect is unreliable on tiny frames and must not block them."""
    check = metric_checks.crop_check(_info(width=8, height=8), _video(), _profile())

    assert check.status == "skip"
    assert check.reason == "frame_too_small"


def test_crop_check_allows_declared_bars() -> None:
    """Symmetric bars declared by the effect are expected geometry."""
    check = metric_checks.crop_check(
        _info(),
        _video(crop=(320, 180, 0, 30)),
        _profile(QcExpectations(bars="both")),
    )

    assert check.status == "pass"


def test_crop_check_rejects_undeclared_symmetric_bars() -> None:
    """Symmetric black bars without a declaration block the render."""
    check = metric_checks.crop_check(
        _info(),
        _video(crop=(320, 180, 0, 30)),
        _profile(),
    )

    assert check.status == "fail"


def test_crop_check_accepts_asymmetric_dark_content() -> None:
    """A one-sided cropdetect trim is dark picture content, not a bar."""
    check = metric_checks.crop_check(
        _info(),
        _video(crop=(292, 240, 28, 0)),
        _profile(),
    )

    assert check.status == "pass"


def test_ssim_skips_a_duration_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    """A changed timeline requires an explicit map before comparing frames."""

    def fail(*args: object, **kwargs: object) -> float:
        raise AssertionError("SSIM must not run without an aligned time grid")

    monkeypatch.setattr(metrics, "measure_ssim", fail)
    check = metric_checks.ssim_check(_info(duration=3.0), _info(duration=2.0), _profile())

    assert check.status == "skip"
    assert check.reason == "duration_mismatch"


def test_vmaf_skips_when_the_filter_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """An optional VMAF metric never crashes a render without libvmaf."""
    monkeypatch.setattr(metrics, "vmaf_available", lambda: False)

    check = metric_checks.vmaf_check(_info(), _info(), _profile())

    assert check.status == "skip"
    assert check.reason == "vmaf_unavailable"


def test_profile_size_overrides_the_output_frame() -> None:
    """An explicit expected size is used by the cropcheck instead of the source."""
    check = metric_checks.crop_check(
        _info(width=320, height=320),
        _video(crop=(320, 180, 0, 70)),
        _profile(QcExpectations(size=Geometry(width=320, height=320), bars="both")),
    )

    assert check.status == "pass"
