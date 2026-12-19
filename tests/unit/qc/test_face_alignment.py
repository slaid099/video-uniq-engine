"""Unit tests for face-guard timeline alignment and corrupted outputs."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.qc import face_check, faces, metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.metrics import FaceDetection, FaceMetrics
from video_uniq_engine.schemas.qc.models import FrameTimeline, QcProfile
from video_uniq_engine.schemas.result.models import Segment

_FACE = FaceDetection(x=4, y=4, width=16, height=16, confidence=0.9)


def _info(
    path: str = "/tmp/output.mp4",
    *,
    duration: float = 2.0,
    fps: float = 30.0,
) -> MediaInfo:
    """Build minimal media info for alignment tests."""
    return MediaInfo(
        path=Path(path),
        duration=duration,
        width=320,
        height=240,
        fps=fps,
        nominal_fps=fps,
        video_duration=duration,
        audio_duration=duration,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )


def _passing() -> FaceMetrics:
    """Return face measurements that clear every default threshold."""
    return FaceMetrics(
        status="ok",
        reason=None,
        no_faces=False,
        error=None,
        frames_compared=3,
        source_faces=3,
        output_faces=3,
        source_mean_confidence=4.0,
        output_mean_confidence=3.0,
        matched_regions=3,
        crop_ssim_mean=0.9,
        crop_ssim_min=0.85,
        crop_psnr_mean=25.0,
        crop_psnr_min=20.0,
    )


def _capture(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    """Replace the face metric with a capture that records its arguments."""
    calls: list[dict[str, object]] = []

    def capture(source: Path, output: Path, **kwargs: object) -> FaceMetrics:
        calls.append(kwargs)
        return _passing()

    monkeypatch.setattr(metrics, "measure_faces", capture)
    return calls


def _noise_frames(seed: int, frames: int = 3) -> NDArray[np.uint8]:
    """Return deterministic unrelated frames with a fixed detector box."""
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(frames, 24, 24, 3), dtype=np.uint8)


def _install_sampled_faces(
    monkeypatch: pytest.MonkeyPatch,
    source_frames: NDArray[np.uint8],
    output_frames: NDArray[np.uint8],
) -> None:
    """Run the real metric with injected frames and a constant detector."""
    mapping = {"source.mp4": source_frames, "output.mp4": output_frames}

    def sample(path: Path) -> NDArray[np.uint8]:
        return mapping[path.name]

    def wrapped(source: Path, output: Path, **kwargs: object) -> FaceMetrics:
        return faces.measure_faces(
            source,
            output,
            sampler=sample,
            detector=lambda frame: [_FACE],
            **kwargs,
        )

    monkeypatch.setattr(metrics, "measure_faces", wrapped)


def test_identity_profile_samples_both_timelines_by_timestamp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A plain profile keeps timestamp sampling without a source seek."""
    calls = _capture(monkeypatch)

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4"),
        QcProfile(),
    )

    assert check.status == "pass"
    assert calls == [
        {
            "max_width": 320,
            "sample_fps": 1.0,
            "source_start": 0.0,
            "frame_aligned": False,
        }
    ]


def test_time_trim_seeks_the_source_by_source_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A trim aligns sampled output timestamps after the declared source seek."""
    calls = _capture(monkeypatch)
    profile = QcProfile(source_start=0.5, expected_duration=1.5)

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4", duration=2.0),
        _info("/tmp/output.mp4", duration=1.5),
        profile,
    )

    assert check.status == "pass"
    assert calls[0]["source_start"] == 0.5
    assert calls[0]["frame_aligned"] is False


def test_segment_speed_aligns_equal_frame_indices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A frame-preserving retime compares equal frame indices on both files."""
    calls = _capture(monkeypatch)
    profile = QcProfile(
        temporal_mapping="segment_map",
        time_alignment="frame_index",
        expected_duration=1.8,
        expected_fps=36.0,
    )
    segments = (Segment(start=0.0, end=1.0, speed=1.1), Segment(start=1.0, end=2.0, speed=0.9))

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4", duration=1.8, fps=36.0),
        profile,
        segments,
    )

    assert check.status == "pass"
    assert calls[0]["frame_aligned"] is True
    assert calls[0]["source_start"] == 0.0


def test_cut_segments_are_rejected_even_with_frame_index_alignment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cut breaks equal frame indices, so the guard skips with a reason."""
    monkeypatch.setattr(
        metrics,
        "measure_faces",
        lambda *args, **kwargs: pytest.fail("misaligned samples must not run"),
    )
    profile = QcProfile(temporal_mapping="segment_map", time_alignment="frame_index")
    segments = (Segment(start=0.0, end=1.0, speed=1.0), Segment(start=1.5, end=2.0, speed=1.0))

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4"),
        profile,
        segments,
    )

    assert check.status == "skip"
    assert check.reason == "time_map_required"


def test_frame_timeline_map_blocks_face_sampling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A blend/repeat map needs an exact map before faces can be compared."""
    monkeypatch.setattr(
        metrics,
        "measure_faces",
        lambda *args, **kwargs: pytest.fail("mapped samples must not run"),
    )
    profile = QcProfile(
        time_alignment="frame_index",
        frame_timelines=(FrameTimeline(source_fps=30.0, output_fps=30.0, drop_first=True),),
    )

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4"),
        profile,
    )

    assert check.status == "skip"
    assert check.reason == "time_map_required"
    assert check.metrics["frame_timelines"] == 1


@pytest.mark.parametrize(
    ("profile_kwargs", "segments", "output_kwargs", "reason"),
    [
        (
            {"temporal_mapping": "segment_map"},
            (Segment(start=0.0, end=2.0, speed=1.0),),
            {},
            "time_map_required",
        ),
        (
            {"temporal_mapping": "segment_map"},
            (Segment(start=0.0, end=2.0, speed=1.1),),
            {},
            "time_map_required",
        ),
        (
            {"expected_fps": 25.0},
            (),
            {},
            "time_map_required",
        ),
        (
            {},
            (),
            {"fps": 25.0},
            "time_map_required",
        ),
        (
            {"expected_duration": 1.9},
            (),
            {},
            "time_map_required",
        ),
        (
            {},
            (),
            {"duration": 2.5},
            "duration_mismatch",
        ),
    ],
)
def test_unmappable_timelines_skip_with_a_reason(
    monkeypatch: pytest.MonkeyPatch,
    profile_kwargs: dict[str, Any],
    segments: tuple[Segment, ...],
    output_kwargs: dict[str, Any],
    reason: str,
) -> None:
    """Every timeline shift without exact alignment refuses to compare samples."""
    monkeypatch.setattr(
        metrics,
        "measure_faces",
        lambda *args, **kwargs: pytest.fail("unmapped samples must not run"),
    )

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4", **output_kwargs),
        QcProfile(**profile_kwargs),
        segments,
    )

    assert check.status == "skip"
    assert check.reason == reason
    assert check.metrics["time_alignment"] == "strict"


def test_off_grid_segments_skip_frame_index_alignment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Segments that do not start at zero cannot map equal frame indices."""
    monkeypatch.setattr(
        metrics,
        "measure_faces",
        lambda *args, **kwargs: pytest.fail("off-grid samples must not run"),
    )
    profile = QcProfile(temporal_mapping="segment_map", time_alignment="frame_index")

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4"),
        profile,
        (Segment(start=0.25, end=2.0, speed=1.0),),
    )

    assert check.status == "skip"
    assert check.reason == "time_map_required"


def test_corrupted_output_crops_fail_the_face_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Matched boxes cannot hide severely corrupted face crops."""
    _install_sampled_faces(monkeypatch, _noise_frames(1), _noise_frames(2))

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4"),
        QcProfile(),
    )

    assert check.status == "fail"
    assert "crop_ssim_mean below" in check.details
    assert check.metrics["matched_regions"] == 3
    assert check.metrics["crop_ssim_mean"] < 0.7


def test_misaligned_frames_fail_the_face_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A time-shifted output compares unrelated frames and fails closed."""
    source_frames = _noise_frames(3)
    _install_sampled_faces(monkeypatch, source_frames, np.roll(source_frames, 1, axis=0))

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4"),
        QcProfile(),
    )

    assert check.status == "fail"
    assert "crop_ssim_mean below" in check.details
    assert check.metrics["frames_compared"] == 3


def test_sampling_commands_use_trim_seek_and_shared_frame_stride(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The FFmpeg sampler applies the source seek and common frame-index stride."""
    info = MediaInfo(
        path=Path("/tmp/source.mp4"),
        duration=2.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=2.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )
    commands: list[list[str]] = []

    def run(args: list[str]) -> SimpleNamespace:
        commands.append(args)
        return SimpleNamespace(stdout=b"")

    monkeypatch.setattr(faces.ffmpeg, "probe_media", lambda path: info)
    monkeypatch.setattr(faces.ffmpeg, "run_ffmpeg", run)

    result = faces.measure_faces(
        Path("/tmp/source.mp4"),
        Path("/tmp/output.mp4"),
        max_width=160,
        sample_fps=1.0,
        frame_aligned=True,
    )

    assert result.reason == "no_frames"
    assert len(commands) == 2
    for command in commands:
        joined = " ".join(command)
        assert r"select='not(mod(n\,30))'" in joined
        assert "-fps_mode passthrough" in joined
        assert "-ss" not in command

    commands.clear()
    faces.measure_faces(
        Path("/tmp/source.mp4"),
        Path("/tmp/output.mp4"),
        source_start=0.15,
    )

    source_command, output_command = commands
    assert source_command[source_command.index("-ss") + 1] == "0.150000"
    assert "-ss" not in output_command
    assert "fps=1," in " ".join(source_command)
    assert "fps=1," in " ".join(output_command)
