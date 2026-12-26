"""Shared fakes for production render request tests."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.render import ffmpeg_cmd, qc_stage, service
from video_uniq_engine.schemas.job.models import RenderRequest
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.result.models import QcReport


def media_info(
    path: Path,
    *,
    duration: float = 2.0,
    width: int = 320,
    height: int = 240,
    fps: float = 30.0,
    audio_streams: int = 1,
    size_bytes: int | None = 1_000_000,
) -> MediaInfo:
    """Build media info for a mocked probe."""
    return MediaInfo(
        path=path,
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
        size_bytes=size_bytes,
    )


def completed_process() -> subprocess.CompletedProcess[bytes]:
    """Build a successful completed process."""
    return subprocess.CompletedProcess(args=["ffmpeg"], returncode=0, stdout=b"", stderr=b"")


def read_result(path: Path) -> dict[str, Any]:
    """Read a result document from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def install_success_mocks(
    monkeypatch: pytest.MonkeyPatch,
    input_path: Path,
    *,
    qc_report: QcReport | None = None,
) -> None:
    """Install successful probe, FFmpeg and QC fakes for one request."""
    rendered = media_info(input_path)
    report = qc_report or QcReport(passed=True, checks=(), suspicious_timestamps=())

    def probe(path: Path) -> MediaInfo:
        if path == input_path:
            return rendered
        return media_info(path)

    def fake_ffmpeg(
        args: list[str], *, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        Path(args[-1]).write_bytes(b"rendered bytes")
        return completed_process()

    monkeypatch.setattr(service, "ffmpeg_version", lambda: "7.0.2-test")
    monkeypatch.setattr(service, "probe_media", probe)
    monkeypatch.setattr(qc_stage, "probe_media", probe)
    monkeypatch.setattr(ffmpeg_cmd, "run_ffmpeg", fake_ffmpeg)
    monkeypatch.setattr(qc_stage, "run_qc", lambda **kwargs: report)


def request(
    tmp_path: Path,
    source: Path,
    profile: str,
    *,
    copy_index: int = 3,
    attempt: int = 1,
    seed: int | None = None,
    stem: str = "attempt",
    max_output_bytes: int | None = None,
) -> RenderRequest:
    """Build a production request with absolute temporary paths."""
    payload: dict[str, Any] = {
        "input": source,
        "output": tmp_path / f"{stem}.mp4",
        "profile": profile,
        "copy_index": copy_index,
        "attempt": attempt,
        "result": tmp_path / f"{stem}.json",
        "seed": seed,
    }
    if max_output_bytes is not None:
        payload["max_output_bytes"] = max_output_bytes
    return RenderRequest(**payload)
