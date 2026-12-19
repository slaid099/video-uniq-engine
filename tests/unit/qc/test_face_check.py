"""Unit tests for the runtime face-preservation guard check."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import face_check, metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.metrics import FaceMetrics
from video_uniq_engine.schemas.qc.models import QcProfile


def _info(path: str) -> MediaInfo:
    """Build minimal media info for a guard check."""
    return MediaInfo(
        path=Path(path),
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


def _measured(**overrides: object) -> FaceMetrics:
    """Build passing face measurements with targeted deviations."""
    values: dict[str, object] = {
        "status": "ok",
        "reason": None,
        "no_faces": False,
        "error": None,
        "frames_compared": 3,
        "source_faces": 3,
        "output_faces": 3,
        "source_mean_confidence": 4.0,
        "output_mean_confidence": 3.0,
        "matched_regions": 3,
        "crop_ssim_mean": 0.90,
        "crop_ssim_min": 0.85,
        "crop_psnr_mean": 25.0,
        "crop_psnr_min": 21.0,
    }
    values.update(overrides)
    return FaceMetrics(**values)  # type: ignore[arg-type]


def _run(monkeypatch: pytest.MonkeyPatch, measured: FaceMetrics, **profile: object):
    """Run the face check with an injected face measurement."""
    monkeypatch.setattr(metrics, "measure_faces", lambda *args, **kwargs: measured)
    return face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4"),
        QcProfile(**profile),
    )


def test_face_check_skips_when_the_source_has_no_faces(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A source without faces is an explicit reasoned skip, never a failure."""
    measured = _measured(
        status="skip",
        reason="no_faces",
        no_faces=True,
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

    check = _run(monkeypatch, measured)

    assert check.status == "skip"
    assert check.reason == "no_faces"
    assert check.metrics["source_faces"] == 0
    assert check.metrics["face_match_ratio_min"] == 0.6
    assert check.metrics["face_ssim_min"] == 0.7
    assert check.metrics["face_psnr_min"] == 18.0


def test_face_check_skips_when_no_sampled_frames_exist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty sample reports its own technical reason instead of no_faces."""
    measured = _measured(status="skip", reason="no_frames", no_faces=True, frames_compared=0)

    check = _run(monkeypatch, measured)

    assert check.status == "skip"
    assert check.reason == "no_frames"


def test_face_check_passes_matched_partial_faces(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Partial per-frame matches clear the aggregate ratio and crop limits."""
    measured = _measured(matched_regions=2)

    check = _run(monkeypatch, measured)

    assert check.status == "pass"
    assert check.metrics["match_ratio"] == pytest.approx(0.666667)
    assert check.metrics["confidence_ratio"] == pytest.approx(0.75)
    assert check.metrics["crop_ssim_mean"] == pytest.approx(0.9)
    assert check.metrics["crop_psnr_mean"] == pytest.approx(25.0)


def test_face_check_passes_a_short_output_with_its_common_frames(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A shorter output is judged on the frames both samples contain."""
    measured = _measured(
        frames_compared=1,
        source_faces=1,
        output_faces=1,
        matched_regions=1,
    )

    check = _run(monkeypatch, measured)

    assert check.status == "pass"
    assert check.metrics["frames_compared"] == 1
    assert check.metrics["match_ratio"] == 1.0


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        (
            {"matched_regions": 0, "output_faces": 0, "output_mean_confidence": None},
            "matched_regions 0/3",
        ),
        ({"matched_regions": 1}, "matched_regions 1/3"),
        ({"output_mean_confidence": 1.0}, "confidence_ratio below"),
        ({"crop_ssim_mean": 0.5}, "crop_ssim_mean below"),
        ({"crop_psnr_mean": 12.0}, "crop_psnr_mean below"),
        ({"crop_ssim_mean": None}, "crop_ssim_mean below"),
    ],
)
def test_face_check_fails_each_degraded_metric(
    monkeypatch: pytest.MonkeyPatch,
    overrides: dict[str, object],
    expected: str,
) -> None:
    """A vanished, weak or distorted face fails with the offending metric."""
    check = _run(monkeypatch, _measured(**overrides))

    assert check.status == "fail"
    assert expected in check.details


def test_face_check_turns_a_measurement_error_into_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A broken measurement cannot silently pass the guard."""
    measured = _measured(
        status="skip",
        reason="face_measurement_failed",
        error="sampler crashed",
    )

    check = _run(monkeypatch, measured)

    assert check.status == "fail"
    assert "sampler crashed" in check.details
    assert check.metrics["face_ssim_min"] == 0.7


def test_face_check_turns_an_engine_error_into_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An exception from the metric wrapper fails closed."""

    def fail(*args: object, **kwargs: object) -> FaceMetrics:
        raise EngineError("qc_error", "bad frame stream")

    monkeypatch.setattr(metrics, "measure_faces", fail)

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4"),
        QcProfile(),
    )

    assert check.status == "fail"
    assert "bad frame stream" in check.details


def test_face_check_uses_profile_thresholds_and_sampling_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A profile override changes verdicts and passes sampling settings down."""
    calls: list[dict[str, object]] = []
    measured = _measured(
        matched_regions=1,
        source_faces=3,
        source_mean_confidence=4.0,
        output_mean_confidence=1.5,
        crop_ssim_mean=0.55,
        crop_psnr_mean=11.0,
    )

    def capture(source: Path, output: Path, **kwargs: object) -> FaceMetrics:
        calls.append(kwargs)
        return measured

    monkeypatch.setattr(metrics, "measure_faces", capture)
    profile = QcProfile(
        face_ssim_min=0.5,
        face_psnr_min=10.0,
        face_match_ratio_min=0.3,
        face_confidence_ratio_min=0.35,
        face_sample_fps=2.0,
        face_max_width=160,
    )

    check = face_check.face_preservation_check(
        _info("/tmp/source.mp4"),
        _info("/tmp/output.mp4"),
        profile,
    )

    assert check.status == "pass"
    assert calls == [
        {
            "max_width": 160,
            "sample_fps": 2.0,
            "source_start": 0.0,
            "frame_aligned": False,
        }
    ]
    assert check.metrics["face_ssim_min"] == 0.5
    assert check.metrics["face_psnr_min"] == 10.0
    assert check.metrics["face_match_ratio_min"] == 0.3
    assert check.metrics["face_confidence_ratio_min"] == 0.35
