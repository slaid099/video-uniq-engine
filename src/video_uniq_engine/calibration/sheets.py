"""Contact-sheet construction from FFmpeg frames without Pillow."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.utils import ffmpeg

__all__ = ["create_contact_sheet", "source_timestamps"]

_SAMPLE_FPS = 2.0
_MAX_DIMENSION = 224
_PADDING = 8
_LABEL_HEIGHT = 22
_HEADER_HEIGHT = 26
_BACKGROUND = 32
_SHEET_FRAMES = 3


@dataclass(frozen=True)
class _Sample:
    """One sampled RGB frame and its content timestamp in seconds."""

    timestamp_s: float
    image: NDArray[np.uint8]


def create_contact_sheet(
    source: Path,
    output: Path,
    png_path: Path,
    *,
    category: str,
    case_id: str,
    video_id: str,
    attempt: int,
) -> dict[str, Any]:
    """Build a readable source/result contact sheet PNG and return its cell map.

    Source and result cells for the same timestamp sit in adjacent columns so
    the two pictures can be compared side by side. The returned map records
    every cell rectangle, kind and timecode and must be written as JSON by the
    caller.

    Args:
        source: Original real-corpus video path.
        output: Rendered result video path.
        png_path: Destination PNG path.
        category: Corpus category, ``voice`` or ``music``.
        case_id: Calibration case identifier.
        video_id: Corpus entry identifier.
        attempt: Attempt number of the render.

    Returns:
        JSON-serializable map of sheet geometry and cells with timestamps.

    Raises:
        EngineError: ``contact_sheet_failed`` when frames cannot be sampled or
            the PNG cannot be written.
    """
    source_samples = _extract_samples(source)
    result_samples = _extract_samples(output)
    if not source_samples or not result_samples:
        raise EngineError(
            "contact_sheet_failed",
            f"contact sheet needs frames from {source.name} and {output.name}",
        )
    picks = _pick_samples(source_samples, _SHEET_FRAMES)
    pairs = [(sample, _nearest_sample(result_samples, sample.timestamp_s)) for sample in picks]
    title = f"{category}/{case_id}/{video_id} attempt {attempt}"
    image, cell_map = _compose(pairs, title)
    for cell in cell_map["cells"]:
        cell["video_path"] = str(source) if cell["kind"] == "source" else str(output)
    try:
        png_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise EngineError(
            "contact_sheet_failed",
            f"cannot create contact sheet directory: {exc.strerror or exc}",
        ) from exc
    if not cv2.imwrite(str(png_path), image):
        raise EngineError("contact_sheet_failed", f"cannot write contact sheet: {png_path}")
    cell_map.update(
        {
            "schema_version": 1,
            "category": category,
            "case_id": case_id,
            "video_id": video_id,
            "attempt": attempt,
            "source": str(source),
            "output": str(output),
            "png": str(png_path),
            "png_width": int(image.shape[1]),
            "png_height": int(image.shape[0]),
        }
    )
    return cell_map


def source_timestamps(cell_map: dict[str, Any]) -> list[float]:
    """Extract deterministic source-timestamp values from a contact-sheet map."""
    cells = cell_map.get("cells")
    if not isinstance(cells, list):
        return []
    timestamps: list[float] = []
    for cell in cells:
        if not isinstance(cell, dict) or cell.get("kind") != "source":
            continue
        timestamp = cell.get("timestamp_s")
        if isinstance(timestamp, (int, float)) and not isinstance(timestamp, bool):
            timestamps.append(float(timestamp))
    return timestamps


def _extract_samples(path: Path) -> list[_Sample]:
    """Decode a low-rate RGB sample of one video through FFmpeg rawvideo."""
    info = ffmpeg.probe_media(path)
    source_width = info.display_width
    source_height = info.display_height
    if source_width <= 0 or source_height <= 0:
        raise EngineError("contact_sheet_failed", f"invalid video geometry: {path.name}")
    scale = _MAX_DIMENSION / max(source_width, source_height)
    width = max(2, round(source_width * scale))
    height = max(2, round(source_height * scale))
    filter_spec = f"fps={_SAMPLE_FPS},scale={width}:{height}:flags=bilinear,format=rgb24"
    completed = ffmpeg.run_ffmpeg(
        [
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-an",
            "-sn",
            "-dn",
            "-vf",
            filter_spec,
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
    )
    frame_bytes = width * height * 3
    raw = completed.stdout
    if not raw:
        return []
    if len(raw) % frame_bytes != 0:
        raise EngineError(
            "contact_sheet_failed",
            f"sampled frame stream has an unexpected size for {path.name}",
        )
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, height, width, 3).copy()
    return [
        _Sample(timestamp_s=round((index + 0.5) / _SAMPLE_FPS, 3), image=frames[index])
        for index in range(frames.shape[0])
    ]


def _pick_samples(samples: list[_Sample], count: int) -> list[_Sample]:
    """Pick up to ``count`` evenly spaced samples across the list."""
    if len(samples) <= count:
        return list(samples)
    if count <= 1:
        return [samples[0]]
    indices = [round(index * (len(samples) - 1) / (count - 1)) for index in range(count)]
    return [samples[index] for index in indices]


def _nearest_sample(samples: list[_Sample], timestamp_s: float) -> _Sample:
    """Return the result sample closest in time to one source timestamp."""
    return min(
        samples,
        key=lambda sample: (abs(sample.timestamp_s - timestamp_s), sample.timestamp_s),
    )


def _compose(
    pairs: list[tuple[_Sample, _Sample]],
    title: str,
) -> tuple[NDArray[np.uint8], dict[str, Any]]:
    """Draw the sheet image and return it with its cell-map dictionary."""
    cell_width, cell_height = _cell_size(pairs[0][0].image)
    columns = 2 * len(pairs)
    total_cell_height = _LABEL_HEIGHT + cell_height
    sheet_width = _PADDING + columns * (cell_width + _PADDING)
    sheet_height = _HEADER_HEIGHT + _PADDING + total_cell_height + _PADDING
    sheet = _blank_sheet(sheet_width, sheet_height, title)
    cells = _draw_pairs(sheet, pairs, cell_width, cell_height, total_cell_height)
    cell_map = {
        "columns": columns,
        "rows": 1,
        "cell_width": cell_width,
        "cell_height": total_cell_height,
        "label_height": _LABEL_HEIGHT,
        "padding": _PADDING,
        "cells": cells,
    }
    return sheet, cell_map


def _blank_sheet(width: int, height: int, title: str) -> NDArray[np.uint8]:
    """Create the dark sheet canvas with its single header title."""
    sheet = np.full((height, width, 3), _BACKGROUND, dtype=np.uint8)
    cv2.putText(
        sheet,
        title[:120],
        (_PADDING, 18),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45,
        (235, 235, 235),
        1,
        cv2.LINE_AA,
    )
    return sheet


def _draw_pairs(
    sheet: NDArray[np.uint8],
    pairs: list[tuple[_Sample, _Sample]],
    cell_width: int,
    cell_height: int,
    total_cell_height: int,
) -> list[dict[str, Any]]:
    """Draw adjacent source/result cells and return their map entries."""
    cells: list[dict[str, Any]] = []
    for index, (source_sample, result_sample) in enumerate(pairs):
        for offset, (kind, sample, source_time) in enumerate(
            (
                ("source", source_sample, source_sample.timestamp_s),
                ("result", result_sample, source_sample.timestamp_s),
            )
        ):
            column = index * 2 + offset
            x = _PADDING + column * (cell_width + _PADDING)
            y = _HEADER_HEIGHT + _PADDING
            label = f"{kind} {sample.timestamp_s:.2f}s"
            _draw_cell(sheet, sample.image, x, y, cell_width, cell_height, label)
            cells.append(
                {
                    "row": 0,
                    "column": column,
                    "kind": kind,
                    "timestamp_s": round(sample.timestamp_s, 3),
                    "source_timestamp_s": round(source_time, 3),
                    "x": x,
                    "y": y,
                    "width": cell_width,
                    "height": total_cell_height,
                    "image_y": y + _LABEL_HEIGHT,
                    "image_height": cell_height,
                    "label": label,
                }
            )
    return cells


def _cell_size(image: NDArray[np.uint8]) -> tuple[int, int]:
    """Return the common cell width and image height from the source frame."""
    height, width = image.shape[:2]
    return int(width), int(height)


def _draw_cell(
    sheet: NDArray[np.uint8],
    image: NDArray[np.uint8],
    x: int,
    y: int,
    width: int,
    height: int,
    label: str,
) -> None:
    """Place one RGB sample with its caption into the BGR sheet canvas."""
    if image.shape[0] != height or image.shape[1] != width:
        resized = cv2.resize(image, (width, height), interpolation=cv2.INTER_LINEAR)
        image = np.asarray(resized, dtype=np.uint8)
    bgr = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    sheet[y : y + height, x : x + width] = 48
    cv2.putText(
        sheet,
        label,
        (x + 3, y + 15),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.42,
        (240, 240, 240),
        1,
        cv2.LINE_AA,
    )
    sheet[y + _LABEL_HEIGHT : y + _LABEL_HEIGHT + height, x : x + width] = bgr
