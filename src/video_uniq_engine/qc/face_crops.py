"""Face-box matching and crop similarity for the offline face metric."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import cv2
import numpy as np
from numpy.typing import NDArray

from video_uniq_engine.schemas.qc.metrics import FaceDetection, FaceMetrics

__all__ = ["compare_faces"]

_MAX_FRAME_SAMPLES = 3
_C1 = (0.01 * 255.0) ** 2
_C2 = (0.03 * 255.0) ** 2
_Detector = Callable[[NDArray[np.uint8]], Sequence[FaceDetection]]


@dataclass
class _Collected:
    """Accumulated per-frame detections and crop similarities."""

    source_total: int = 0
    output_total: int = 0
    frames_compared: int = 0
    source_confidences: list[float] = field(default_factory=list)
    output_confidences: list[float] = field(default_factory=list)
    matched_regions: int = 0
    ssim_values: list[float] = field(default_factory=list)
    psnr_values: list[float] = field(default_factory=list)


def compare_faces(
    source_frames: NDArray[np.uint8],
    output_frames: NDArray[np.uint8],
    total: int,
    detect: _Detector,
) -> FaceMetrics:
    """Compare injected or detected face boxes across matched sampled frames.

    Args:
        source_frames: Source RGB frames shaped ``(n, h, w, 3)``.
        output_frames: Result RGB frames shaped ``(n, h, w, 3)``.
        total: Number of common frames to compare from index zero.
        detect: Face detector callback used for both sides.

    Returns:
        The face-preservation metric result; a source without any face is a
        reasoned ``no_faces`` skip.
    """
    collected = _collect(source_frames, output_frames, total, detect)
    return _metrics_from(collected)


def _collect(
    source_frames: NDArray[np.uint8],
    output_frames: NDArray[np.uint8],
    total: int,
    detect: _Detector,
) -> _Collected:
    """Compare detector results on evenly spaced common frame indices."""
    collected = _Collected()
    if total == 0:
        _collect_source_only(collected, source_frames, detect)
        return collected
    for index in _sample_indices(total):
        source_faces = _sorted_faces(detect(source_frames[index]))
        output_faces = _sorted_faces(detect(output_frames[index]))
        collected.frames_compared += 1
        collected.source_total += len(source_faces)
        collected.output_total += len(output_faces)
        collected.source_confidences.extend(face.confidence for face in source_faces)
        collected.output_confidences.extend(face.confidence for face in output_faces)
        for source_face, output_face in _match_faces(source_faces, output_faces):
            _compare_pair(
                collected,
                source_frames[index],
                output_frames[index],
                source_face,
                output_face,
            )
    return collected


def _collect_source_only(
    collected: _Collected,
    source_frames: NDArray[np.uint8],
    detect: _Detector,
) -> None:
    """Detect source faces when the output has no sampled frames to compare."""
    for index in _sample_indices(len(source_frames)):
        source_faces = _sorted_faces(detect(source_frames[index]))
        collected.frames_compared += 1
        collected.source_total += len(source_faces)
        collected.source_confidences.extend(face.confidence for face in source_faces)


def _sample_indices(total: int, limit: int = _MAX_FRAME_SAMPLES) -> list[int]:
    """Pick up to ``limit`` evenly spaced indices from ``0..total-1``."""
    if total <= limit:
        return list(range(total))
    return [round(index * (total - 1) / (limit - 1)) for index in range(limit)]


def _sorted_faces(faces: Sequence[FaceDetection]) -> tuple[FaceDetection, ...]:
    """Sort injected or detected faces into a deterministic matching order."""
    return tuple(
        sorted(faces, key=lambda face: (face.x, face.y, face.width, face.height, -face.confidence))
    )


def _match_faces(
    source_faces: tuple[FaceDetection, ...],
    output_faces: tuple[FaceDetection, ...],
) -> list[tuple[FaceDetection, FaceDetection]]:
    """Match faces one-to-one by nearest centre in the same sampled frame."""
    pairs: list[tuple[FaceDetection, FaceDetection]] = []
    used: set[int] = set()
    for source_face in source_faces:
        best_index: int | None = None
        best_distance = math.inf
        source_center = _center(source_face)
        for index, output_face in enumerate(output_faces):
            if index in used:
                continue
            distance = _squared_distance(source_center, _center(output_face))
            if distance < best_distance:
                best_distance = distance
                best_index = index
        if best_index is not None:
            used.add(best_index)
            pairs.append((source_face, output_faces[best_index]))
    return pairs


def _center(face: FaceDetection) -> tuple[float, float]:
    """Return the face box centre."""
    return face.x + face.width / 2.0, face.y + face.height / 2.0


def _squared_distance(first: tuple[float, float], second: tuple[float, float]) -> float:
    """Return the squared Euclidean distance between two centres."""
    return (first[0] - second[0]) ** 2 + (first[1] - second[1]) ** 2


def _compare_pair(
    collected: _Collected,
    source_frame: NDArray[np.uint8],
    output_frame: NDArray[np.uint8],
    source_face: FaceDetection,
    output_face: FaceDetection,
) -> None:
    """Measure SSIM and PSNR between one matched pair of grayscale face crops."""
    source_crop = _crop_luma(source_frame, source_face)
    output_crop = _crop_luma(output_frame, output_face)
    if source_crop is None or output_crop is None:
        return
    if output_crop.shape != source_crop.shape:
        resized = cv2.resize(
            output_crop,
            (source_crop.shape[1], source_crop.shape[0]),
            interpolation=cv2.INTER_LINEAR,
        )
        output_crop = np.asarray(resized, dtype=np.float64)
    collected.matched_regions += 1
    collected.ssim_values.append(_crop_ssim(source_crop, output_crop))
    collected.psnr_values.append(_crop_psnr(source_crop, output_crop))


def _crop_luma(frame: NDArray[np.uint8], face: FaceDetection) -> NDArray[np.float64] | None:
    """Clip a face box to frame bounds and return its grayscale luma crop."""
    height, width = frame.shape[:2]
    x1 = max(0, min(width - 1, face.x))
    y1 = max(0, min(height - 1, face.y))
    x2 = max(x1 + 1, min(width, face.x + face.width))
    y2 = max(y1 + 1, min(height, face.y + face.height))
    if x1 >= width or y1 >= height:
        return None
    crop = frame[y1:y2, x1:x2]
    if crop.size == 0:
        return None
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    return np.asarray(gray, dtype=np.float64)


def _crop_ssim(source: NDArray[np.float64], output: NDArray[np.float64]) -> float:
    """Compute the global SSIM of two aligned grayscale crops."""
    mu_source = float(source.mean())
    mu_output = float(output.mean())
    var_source = float(source.var())
    var_output = float(output.var())
    covariance = float(((source - mu_source) * (output - mu_output)).mean())
    numerator = (2.0 * mu_source * mu_output + _C1) * (2.0 * covariance + _C2)
    denominator = (mu_source**2 + mu_output**2 + _C1) * (var_source + var_output + _C2)
    return numerator / denominator


def _crop_psnr(source: NDArray[np.float64], output: NDArray[np.float64]) -> float:
    """Compute PSNR of two aligned grayscale crops, mapping identical to infinity."""
    mse = float(((source - output) ** 2).mean())
    if mse == 0.0:
        return math.inf
    return 10.0 * math.log10((255.0**2) / mse)


def _mean(values: list[float]) -> float | None:
    """Return the arithmetic mean of a possibly empty sample."""
    if not values:
        return None
    return math.fsum(values) / len(values)


def _metrics_from(collected: _Collected) -> FaceMetrics:
    """Convert accumulated evidence into the engine face metric model."""
    no_faces = collected.source_total == 0
    return FaceMetrics(
        status="skip" if no_faces else "ok",
        reason="no_faces" if no_faces else None,
        no_faces=no_faces,
        error=None,
        frames_compared=collected.frames_compared,
        source_faces=collected.source_total,
        output_faces=collected.output_total,
        source_mean_confidence=_mean(collected.source_confidences),
        output_mean_confidence=_mean(collected.output_confidences),
        matched_regions=collected.matched_regions,
        crop_ssim_mean=_mean(collected.ssim_values),
        crop_ssim_min=min(collected.ssim_values, default=None),
        crop_psnr_mean=_mean(collected.psnr_values),
        crop_psnr_min=min(collected.psnr_values, default=None),
    )
