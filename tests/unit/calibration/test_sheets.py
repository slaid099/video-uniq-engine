"""Unit tests for contact-sheet frames, composition and cell maps."""

from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from video_uniq_engine.calibration import sheets
from video_uniq_engine.calibration.sheets import create_contact_sheet, source_timestamps
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.utils import ffmpeg


def _info(path: Path, width: int, height: int) -> MediaInfo:
    """Build a minimal probed media summary."""
    return MediaInfo(
        path=path,
        duration=3.0,
        width=width,
        height=height,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=3.0,
        audio_duration=None,
        video_streams=1,
        audio_streams=0,
        other_streams=0,
    )


def test_source_timestamps_reads_only_source_cells() -> None:
    """Timestamps ignore result cells and malformed cell entries."""
    cell_map = {
        "cells": [
            {"kind": "source", "timestamp_s": 0.25},
            {"kind": "result", "timestamp_s": 0.25},
            {"kind": "source", "timestamp_s": 1.75},
            {"kind": "source", "timestamp_s": "bad"},
            {"kind": "source", "timestamp_s": True},
            "bad",
        ]
    }

    assert source_timestamps(cell_map) == [0.25, 1.75]
    assert source_timestamps({"cells": "bad"}) == []
    assert source_timestamps({}) == []


def test_create_contact_sheet_writes_png_and_adjacent_cell_map(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Source/result cells alternate, carry timecodes and resize mismatched frames."""
    monkeypatch.setattr(sheets, "_MAX_DIMENSION", 8)
    source_frames = np.stack(
        [np.full((6, 8, 3), value, dtype=np.uint8) for value in (10, 20, 30, 40)]
    )
    output_frames = np.stack(
        [np.full((8, 6, 3), value, dtype=np.uint8) for value in (11, 21, 31, 41)]
    )

    def fake_run(args: list[str]) -> subprocess.CompletedProcess[bytes]:
        path = args[args.index("-i") + 1]
        frames = source_frames if path.endswith("source.mp4") else output_frames
        return subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout=frames.tobytes(),
            stderr=b"",
        )

    monkeypatch.setattr(
        ffmpeg,
        "probe_media",
        lambda path: _info(path, 32, 24) if path.name == "source.mp4" else _info(path, 24, 32),
    )
    monkeypatch.setattr(ffmpeg, "run_ffmpeg", fake_run)
    png_path = tmp_path / "nested" / "sheet.png"

    cell_map = create_contact_sheet(
        Path("source.mp4"),
        Path("output.mp4"),
        png_path,
        category="voice",
        case_id="case-a",
        video_id="voice/one",
        attempt=0,
    )

    assert png_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    image = cv2.imread(str(png_path))
    assert image is not None
    assert image.shape[0] == cell_map["png_height"]
    assert image.shape[1] == cell_map["png_width"]
    assert cell_map["category"] == "voice"
    assert cell_map["case_id"] == "case-a"
    assert cell_map["video_id"] == "voice/one"
    assert cell_map["attempt"] == 0
    assert cell_map["columns"] == 6
    assert cell_map["rows"] == 1
    kinds = [cell["kind"] for cell in cell_map["cells"]]
    assert kinds == ["source", "result"] * 3
    columns = [cell["column"] for cell in cell_map["cells"]]
    assert columns == [0, 1, 2, 3, 4, 5]
    assert {cell["video_path"] for cell in cell_map["cells"] if cell["kind"] == "source"} == {
        "source.mp4"
    }
    assert {cell["video_path"] for cell in cell_map["cells"] if cell["kind"] == "result"} == {
        "output.mp4"
    }
    for cell in cell_map["cells"]:
        assert cell["width"] == 8
        assert cell["height"] == cell_map["cell_height"]
        assert cell["image_height"] == 6
    assert source_timestamps(cell_map) == [0.25, 1.25, 1.75]


def test_create_contact_sheet_single_frame_and_pick_first(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Short clips with one frame work, and a one-pick limit keeps the first."""
    monkeypatch.setattr(sheets, "_MAX_DIMENSION", 4)
    frame = np.zeros((1, 4, 4, 3), dtype=np.uint8)
    monkeypatch.setattr(ffmpeg, "probe_media", lambda path: _info(path, 4, 4))
    monkeypatch.setattr(
        ffmpeg,
        "run_ffmpeg",
        lambda args: subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout=frame.tobytes(),
            stderr=b"",
        ),
    )
    png_path = tmp_path / "single.png"

    cell_map = create_contact_sheet(
        Path("source.mp4"),
        Path("output.mp4"),
        png_path,
        category="music",
        case_id="single",
        video_id="music/one",
        attempt=1,
    )

    assert cell_map["columns"] == 2
    assert len(cell_map["cells"]) == 2
    samples = [sheets._Sample(0.25, frame[0]), sheets._Sample(0.75, frame[0])]
    assert [sample.timestamp_s for sample in sheets._pick_samples(samples, 1)] == [0.25]


def test_create_contact_sheet_rejects_bad_streams_and_unwritable_png(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid geometry, empty/truncated streams and write failures raise clearly."""

    def expect_failure(
        *,
        info: MediaInfo,
        stdout: bytes,
    ) -> EngineError:
        monkeypatch.setattr(ffmpeg, "probe_media", lambda path: info)
        monkeypatch.setattr(
            ffmpeg,
            "run_ffmpeg",
            lambda args: subprocess.CompletedProcess(
                args=args,
                returncode=0,
                stdout=stdout,
                stderr=b"",
            ),
        )
        with pytest.raises(EngineError) as excinfo:
            create_contact_sheet(
                Path("source.mp4"),
                Path("output.mp4"),
                tmp_path / "sheet.png",
                category="voice",
                case_id="case",
                video_id="video",
                attempt=0,
            )
        return excinfo.value

    invalid_geometry = expect_failure(info=_info(Path("source.mp4"), 0, 0), stdout=b"")
    assert invalid_geometry.code == "contact_sheet_failed"
    assert expect_failure(info=_info(Path("source.mp4"), 4, 4), stdout=b"").code == (
        "contact_sheet_failed"
    )
    assert expect_failure(info=_info(Path("source.mp4"), 4, 4), stdout=b"bad").code == (
        "contact_sheet_failed"
    )


def test_create_contact_sheet_reports_png_write_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed OpenCV PNG write is a clear contact-sheet error."""
    monkeypatch.setattr(sheets, "_MAX_DIMENSION", 4)
    frame = np.zeros((1, 4, 4, 3), dtype=np.uint8)
    monkeypatch.setattr(ffmpeg, "probe_media", lambda path: _info(path, 4, 4))
    monkeypatch.setattr(
        ffmpeg,
        "run_ffmpeg",
        lambda args: subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout=frame.tobytes(),
            stderr=b"",
        ),
    )
    monkeypatch.setattr(sheets.cv2, "imwrite", lambda path, image: False)

    with pytest.raises(EngineError) as excinfo:
        create_contact_sheet(
            Path("source.mp4"),
            Path("output.mp4"),
            tmp_path / "sheet.png",
            category="voice",
            case_id="case",
            video_id="video",
            attempt=0,
        )

    assert excinfo.value.code == "contact_sheet_failed"
