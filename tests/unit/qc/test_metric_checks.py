"""Unit tests for objective metric checks and their skip/fail boundaries."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.qc.timeline_frames import output_frame_order
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import (
    FrameTimeline,
    Geometry,
    QcExpectations,
    QcProfile,
    SolidWindow,
)

_BLOCK_FRAMES = 120
_BLOCK_MAP = (0, 1, 1, 2, 2)
_JUMP_YDIF = 20.5915
_SOURCE_P95 = 14.7883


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


def _block_repeat_ydif(
    *,
    adjacent: tuple[float, ...],
) -> tuple[float, ...]:
    """Build repeat blocks that skip source frames at every block boundary."""
    values = [0.0] * _BLOCK_FRAMES
    for block in range(_BLOCK_FRAMES // len(_BLOCK_MAP)):
        start = block * len(_BLOCK_MAP)
        values[start] = 0.0 if block == 0 else _JUMP_YDIF
        values[start + 1] = adjacent[block % len(adjacent)]
        values[start + 3] = adjacent[(block + 1) % len(adjacent)]
    return tuple(values)


def _ladder_block_ydif() -> tuple[float, ...]:
    """Build the recorded ladder pattern: 48 repeats and 37 alternation toggles."""
    values = [0.0] * _BLOCK_FRAMES
    low_jumps = {3, 7, 11, 15, 19}
    for block in range(_BLOCK_FRAMES // len(_BLOCK_MAP)):
        start = block * len(_BLOCK_MAP)
        if block:
            values[start] = 5.0 if block in low_jumps else _JUMP_YDIF
        values[start + 1] = 5.0
        values[start + 3] = 5.0
    values[-2] = _JUMP_YDIF
    return tuple(values)


def _alternation(values: tuple[float, ...], threshold: float = 10.0) -> float:
    """Return how the old basis would alternate, kept only as regression evidence."""
    high = [value > threshold for value in values]
    toggles = sum(1 for left, right in zip(high, high[1:], strict=False) if left != right)
    return toggles / max(1, len(high) - 1)


def _block_source_ydif() -> tuple[float, ...]:
    """Build source differences with the recorded p95 and alternation fraction."""
    values = [7.0] * 124
    for index in (0, 20, 40, 60, 80, 100, 120):
        values[index] = _SOURCE_P95
    values[122] = 12.0
    return tuple(values)


def _block_profile() -> QcProfile:
    """Build the frame_repeat profile that produced the ladder failure."""
    timeline = FrameTimeline(
        source_fps=30.0,
        output_fps=30.0,
        block=len(_BLOCK_MAP),
        frame_map=_BLOCK_MAP,
    )
    return _profile(expected_fps=30.0, frame_timelines=(timeline,))


def test_frame_repeat_block_jumps_are_not_flicker() -> None:
    """Skipped source frames at a repeat-block boundary are motion, not flicker.

    The recorded ``ladder-frame-repeat-025``/``music/011`` numbers are
    reproduced on the old basis: output p95 20.5915, source p95 14.7883,
    alternation 0.521127 against source 0.121951 and 48 repeated frames.
    Every block-boundary difference spans three source frames whose own luma
    variation covers it, so the source-relative basis leaves only motion.
    """
    ydif = _ladder_block_ydif()
    profile = _block_profile()
    mapped = output_frame_order(profile, (), 30.0, len(ydif))
    assert mapped is not None
    _, ids = mapped
    old_basis = tuple(
        value for index, value in enumerate(ydif) if index == 0 or ids[index] != ids[index - 1]
    )
    source_ydif = _block_source_ydif()
    source_stats = metrics.SignalStats(yavg=(10.0,) * len(source_ydif), ydif=source_ydif)

    check = metric_checks.flicker_check(_video(ydif=ydif), source_stats, profile)

    assert profile.flicker_ydif == 10.0
    assert profile.flicker_fraction == 0.25
    assert profile.flicker_source_ratio == 2.0
    assert metrics.percentile(old_basis, 95.0) == pytest.approx(_JUMP_YDIF)
    assert _alternation(old_basis) == pytest.approx(0.521127)
    assert check.status == "pass"
    assert check.metrics["repeated_frames_ignored"] == 48
    assert check.metrics["source_ydif_p95"] == pytest.approx(_SOURCE_P95)
    assert check.metrics["source_alternation_fraction"] == pytest.approx(0.121951)
    assert check.metrics["ydif_p95"] < 10.0


def test_frame_repeat_block_jumps_keep_real_adjacent_flicker() -> None:
    """Alternating luma on adjacent unique frames still fails under the same map."""
    source_ydif = _block_source_ydif()
    source_stats = metrics.SignalStats(yavg=(10.0,) * len(source_ydif), ydif=source_ydif)

    check = metric_checks.flicker_check(
        _video(ydif=_block_repeat_ydif(adjacent=(20.0, 1.0))),
        source_stats,
        _block_profile(),
    )

    assert check.status == "fail"
    assert check.metrics["repeated_frames_ignored"] == 48


def test_frame_repeat_block_jumps_keep_sustained_flicker() -> None:
    """Unexplained high differences at every frame still trip the sustained guard."""
    source_ydif = _block_source_ydif()
    source_stats = metrics.SignalStats(yavg=(10.0,) * len(source_ydif), ydif=source_ydif)

    check = metric_checks.flicker_check(
        _video(ydif=(60.0,) * _BLOCK_FRAMES),
        source_stats,
        _block_profile(),
    )

    assert check.status == "fail"
    assert check.metrics["repeated_frames_ignored"] == 48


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


def test_profile_size_overrides_the_output_frame() -> None:
    """An explicit expected size is used by the cropcheck instead of the source."""
    check = metric_checks.crop_check(
        _info(width=320, height=320),
        _video(crop=(320, 180, 0, 70)),
        _profile(QcExpectations(size=Geometry(width=320, height=320), bars="both")),
    )

    assert check.status == "pass"
