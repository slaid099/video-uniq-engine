"""Unit tests for the offline face-preservation metric."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc import measure_faces as package_measure_faces
from video_uniq_engine.qc.faces import measure_faces
from video_uniq_engine.qc.metrics import measure_faces as metrics_measure_faces
from video_uniq_engine.schemas.qc.metrics import FaceDetection

_BOX = FaceDetection(x=4, y=4, width=16, height=16, confidence=0.9)


def _pattern(base: int, size: int = 24, frames: int = 2) -> NDArray[np.uint8]:
    """Build grayscale RGB frames with a stable local texture."""
    rows, columns = np.mgrid[0:size, 0:size]
    texture = (rows * 3 + columns * 2) % 50
    luma = np.clip(base + texture, 0, 255).astype(np.uint8)
    frame = np.stack([luma, luma, luma], axis=-1)
    return np.stack([frame.copy() for _ in range(frames)], axis=0)


def _sampler(mapping: dict[str, NDArray[np.uint8]]) -> object:
    """Return a sampler keyed by source/output file name."""

    def sample(path: Path) -> NDArray[np.uint8]:
        return mapping[path.name]

    return sample


def test_faces_without_detections_return_skip_reason() -> None:
    """No faces in the source is a reasoned skip, never an exception."""
    frames = _pattern(80)
    result = measure_faces(
        Path("source.mp4"),
        Path("output.mp4"),
        sampler=_sampler({"source.mp4": frames, "output.mp4": frames}),
        detector=lambda frame: [],
    )

    assert result.status == "skip"
    assert result.reason == "no_faces"
    assert result.no_faces is True
    assert result.error is None
    assert result.frames_compared == 2
    assert result.source_faces == 0
    assert result.output_faces == 0
    assert result.matched_regions == 0
    assert result.crop_ssim_mean is None
    assert result.crop_psnr_mean is None


def test_faces_compare_crops_and_detector_is_injectable() -> None:
    """Injected detector boxes drive count, confidence and crop similarity."""
    source_frames = _pattern(50)
    output_frames = _pattern(50)
    output_frames[:, 0, 0, 0] = 100
    output_frames[:, 10, 10, 0] = 250
    confidences: dict[bool, float] = {True: 0.9, False: 0.7}

    def detector(frame: NDArray[np.uint8]) -> list[FaceDetection]:
        is_source = bool(frame[0, 0, 0] < 75)
        return [
            FaceDetection(
                x=4,
                y=4,
                width=16,
                height=16,
                confidence=confidences[is_source],
            )
        ]

    result = measure_faces(
        Path("source.mp4"),
        Path("output.mp4"),
        sampler=_sampler({"source.mp4": source_frames, "output.mp4": output_frames}),
        detector=detector,
    )

    assert result.status == "ok"
    assert result.reason is None
    assert result.no_faces is False
    assert result.frames_compared == 2
    assert result.source_faces == 2
    assert result.output_faces == 2
    assert result.source_mean_confidence == pytest.approx(0.9)
    assert result.output_mean_confidence == pytest.approx(0.7)
    assert result.matched_regions == 2
    assert result.crop_ssim_mean is not None
    assert 0.95 < result.crop_ssim_mean <= 1.0
    assert result.crop_psnr_mean is not None
    assert 30.0 < result.crop_psnr_mean < 60.0
    assert result.crop_ssim_min is not None
    assert result.crop_psnr_min is not None


def test_faces_identical_crops_have_unity_ssim_and_infinite_psnr() -> None:
    """A perfect duplicate keeps SSIM at one and maps identical PSNR to infinity."""
    frames = _pattern(90, frames=1)
    result = measure_faces(
        Path("source.mp4"),
        Path("output.mp4"),
        sampler=_sampler({"source.mp4": frames, "output.mp4": frames}),
        detector=lambda frame: [_BOX],
    )

    assert result.crop_ssim_mean == pytest.approx(1.0)
    assert result.crop_psnr_mean is not None
    assert math.isinf(result.crop_psnr_mean)


def test_faces_shifted_output_box_is_matched_and_compared() -> None:
    """A slightly shifted output box is still matched by nearest centre."""
    source_frames = _pattern(70, frames=1)
    output_frames = _pattern(70, frames=1)

    def detector(frame: NDArray[np.uint8]) -> list[FaceDetection]:
        x = 4 if frame is source_frames[0] else 6
        return [FaceDetection(x=x, y=4, width=16, height=16, confidence=0.8)]

    result = measure_faces(
        Path("source.mp4"),
        Path("output.mp4"),
        sampler=_sampler({"source.mp4": source_frames, "output.mp4": output_frames}),
        detector=detector,
    )

    assert result.matched_regions == 1
    assert result.crop_ssim_mean is not None
    assert 0.0 <= result.crop_ssim_mean <= 1.0


def test_faces_empty_sample_returns_no_frames_skip() -> None:
    """Zero sampled frames is an explicit skip with no_faces set."""
    empty = np.empty((0, 8, 8, 3), dtype=np.uint8)
    result = measure_faces(
        Path("source.mp4"),
        Path("output.mp4"),
        sampler=_sampler({"source.mp4": empty, "output.mp4": empty}),
    )

    assert result.status == "skip"
    assert result.reason == "no_frames"
    assert result.no_faces is True
    assert result.frames_compared == 0


def test_faces_default_detector_loads_bundled_cascade_on_blank_frames() -> None:
    """The default offline cascade runs without network or model files."""
    blank = np.zeros((1, 64, 64, 3), dtype=np.uint8)
    result = measure_faces(
        Path("source.mp4"),
        Path("output.mp4"),
        sampler=_sampler({"source.mp4": blank, "output.mp4": blank}),
    )

    assert result.status == "skip"
    assert result.reason == "no_faces"
    assert result.no_faces is True


def test_faces_sampling_failure_becomes_reasoned_skip() -> None:
    """A sampler error is returned as a skip instead of crashing the caller."""

    def failing(path: Path) -> NDArray[np.uint8]:
        raise EngineError("ffmpeg_not_found", "ffmpeg was not found on PATH")

    result = measure_faces(Path("source.mp4"), Path("output.mp4"), sampler=failing)

    assert result.status == "skip"
    assert result.reason == "face_measurement_failed"
    assert result.no_faces is False
    assert result.error == "ffmpeg was not found on PATH"


def test_faces_unified_exports_reference_one_callable() -> None:
    """The metrics module and package export the same runtime-guard entry."""
    assert package_measure_faces is measure_faces
    assert metrics_measure_faces is measure_faces
