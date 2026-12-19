"""Offline face-preservation measurement with OpenCV's built-in Haar cascade.

The module downloads no models and reads no external configuration: the
cascade ships inside ``opencv-python-headless``. Both the calibration stand and
the future runtime guard call :func:`measure_faces` for one consistent result.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Sequence
from pathlib import Path

import cv2
import cv2.data
import numpy as np
from numpy.typing import NDArray

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc.face_crops import compare_faces
from video_uniq_engine.schemas.qc.metrics import FaceDetection, FaceMetrics
from video_uniq_engine.utils import ffmpeg

__all__ = ["measure_faces"]

_CASCADE_FILE = "haarcascade_frontalface_default.xml"
# Haar reject levels below this floor are weak responses; the synthetic
# testsrc2 pattern scores about 1.9 while corpus frontal faces score above 3.
_MIN_DETECTION_CONFIDENCE = 2.0
_Detector = Callable[[NDArray[np.uint8]], Sequence[FaceDetection]]
_Sampler = Callable[[Path], NDArray[np.uint8]]


def measure_faces(
    source: Path,
    output: Path,
    *,
    detector: _Detector | None = None,
    sampler: _Sampler | None = None,
    max_width: int = 320,
    sample_fps: float = 1.0,
    source_start: float = 0.0,
    frame_aligned: bool = False,
) -> FaceMetrics:
    """Detect and compare faces on sampled frames of a source and its output.

    Args:
        source: Original video path.
        output: Processed video path.
        detector: Optional face detector seam used by tests.
        sampler: Optional frame sampler seam returning ``(n, h, w, 3)`` RGB.
        max_width: Maximum sampled frame width before detection.
        sample_fps: Timeline sampling rate in frames per second.
        source_start: Input-seek offset applied only when sampling the source.
        frame_aligned: Select equal frame indices instead of output timestamps.

    Returns:
        Face-preservation metrics; a missing face in the source or a
        measurement failure is an explicit skip with a reason, never a crash.
    """
    try:
        source_frames, output_frames = _sample_pair(
            source,
            output,
            sampler,
            max_width,
            sample_fps,
            source_start,
            frame_aligned,
        )
    except Exception as exc:
        return _failure_metrics(exc)
    if len(source_frames) == 0:
        return _empty_metrics("no_frames")
    total = min(len(source_frames), len(output_frames))
    try:
        detect = detector or _detect_faces
        return compare_faces(source_frames, output_frames, total, detect)
    except Exception as exc:
        return _failure_metrics(exc)


def _sample_pair(
    source: Path,
    output: Path,
    sampler: _Sampler | None,
    max_width: int,
    sample_fps: float,
    source_start: float,
    frame_aligned: bool,
) -> tuple[NDArray[np.uint8], NDArray[np.uint8]]:
    """Sample both files on the same timestamp or frame-index grid."""
    step = _frame_step(source, sample_fps) if frame_aligned and sampler is None else 1
    source_frames = _sample(
        source,
        sampler,
        max_width,
        sample_fps,
        start=source_start,
        frame_aligned=frame_aligned,
        frame_step=step,
    )
    output_frames = _sample(
        output,
        sampler,
        max_width,
        sample_fps,
        frame_aligned=frame_aligned,
        frame_step=step,
    )
    return source_frames, output_frames


def _frame_step(source: Path, sample_fps: float) -> int:
    """Return the common frame-index stride derived from the source rate."""
    info = ffmpeg.probe_media(source)
    fps = info.fps if info.fps > 0 else info.nominal_fps
    if fps <= 0 or sample_fps <= 0:
        return 1
    return max(1, round(fps / sample_fps))


def _sample(
    path: Path,
    sampler: _Sampler | None,
    max_width: int,
    sample_fps: float,
    *,
    start: float = 0.0,
    frame_aligned: bool = False,
    frame_step: int = 1,
) -> NDArray[np.uint8]:
    """Return sampled RGB frames from an injected sampler or FFmpeg."""
    if sampler is not None:
        return sampler(path)
    return _sample_video_frames(
        path,
        max_width=max_width,
        sample_fps=sample_fps,
        start=start,
        frame_aligned=frame_aligned,
        frame_step=frame_step,
    )


def _sample_video_frames(
    path: Path,
    *,
    max_width: int,
    sample_fps: float,
    start: float,
    frame_aligned: bool,
    frame_step: int,
) -> NDArray[np.uint8]:
    """Decode an RGB sample scaled to the detection width on an aligned grid."""
    info = ffmpeg.probe_media(path)
    width = max(2, min(max_width, info.display_width))
    height = max(2, round(info.display_height * width / max(1, info.display_width)))
    scale = f"scale={width}:{height}:flags=bilinear,format=rgb24"
    command = ["-v", "error"]
    if start > 0:
        command.extend(["-ss", f"{start:.6f}"])
    command.extend(["-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn"])
    if frame_aligned:
        select = f"select='not(mod(n\\,{frame_step}))',{scale}"
        command.extend(["-vf", select, "-fps_mode", "passthrough"])
    else:
        command.extend(["-vf", f"fps={sample_fps:g},{scale}"])
    command.extend(["-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    completed = ffmpeg.run_ffmpeg(command)
    raw = completed.stdout
    if not raw:
        return np.empty((0, height, width, 3), dtype=np.uint8)
    frame_bytes = width * height * 3
    if len(raw) % frame_bytes != 0:
        raise EngineError("qc_error", "sampled face frame stream has an unexpected size")
    frames = np.frombuffer(raw, dtype=np.uint8)
    return frames.reshape(-1, height, width, 3).copy()


@functools.lru_cache(maxsize=1)
def _cascade() -> cv2.CascadeClassifier:
    """Load the bundled Haar frontal-face cascade without any download."""
    path = Path(cv2.data.haarcascades) / _CASCADE_FILE
    cascade = cv2.CascadeClassifier(str(path))
    if cascade.empty():
        raise EngineError("face_model_unavailable", f"Haar cascade could not be loaded: {path}")
    return cascade


def _detect_faces(frame: NDArray[np.uint8]) -> tuple[FaceDetection, ...]:
    """Detect frontal faces with the bundled Haar cascade and reject levels."""
    gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
    rects, _levels, weights = _cascade().detectMultiScale3(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(24, 24),
        outputRejectLevels=True,
    )
    detections = [
        FaceDetection(
            x=int(x),
            y=int(y),
            width=int(width),
            height=int(height),
            confidence=float(weight),
        )
        for (x, y, width, height), weight in zip(rects, weights, strict=False)
        if float(weight) >= _MIN_DETECTION_CONFIDENCE
    ]
    detections.sort(key=lambda face: (face.x, face.y, face.width, face.height, -face.confidence))
    return tuple(detections)


def _empty_metrics(reason: str) -> FaceMetrics:
    """Return a skip result for an empty sample."""
    return FaceMetrics(
        status="skip",
        reason=reason,
        no_faces=True,
        error=None,
        frames_compared=0,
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


def _failure_metrics(exc: BaseException) -> FaceMetrics:
    """Turn a sampling or detection failure into a reasoned skip."""
    message = exc.message if isinstance(exc, EngineError) else str(exc)
    return FaceMetrics(
        status="skip",
        reason="face_measurement_failed",
        no_faces=False,
        error=message,
        frames_compared=0,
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
