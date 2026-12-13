"""Unit tests for running the optional pre-pass before the main render."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.unit.render.request_helpers import media_info, read_result, request

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render import qc_stage, service
from video_uniq_engine.render.profiles import PROFILE_REGISTRY, build_profile
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.result.models import QcReport


def _micro_cuts_profile(monkeypatch: pytest.MonkeyPatch):
    """Register a micro-cuts-only profile for the duration of one test."""
    profile = build_profile("test/microcuts", (ProfileEffect(name="micro_cuts", params={}),))
    monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
    return profile


def _install(monkeypatch: pytest.MonkeyPatch, source: Path) -> None:
    """Install deterministic probe, QC and version fakes."""
    monkeypatch.setattr(service, "ffmpeg_version", lambda: "8.1.0")
    monkeypatch.setattr(service, "probe_media", lambda path: media_info(path, duration=6.0))
    monkeypatch.setattr(qc_stage, "probe_media", lambda path: media_info(path, duration=6.0))
    monkeypatch.setattr(
        qc_stage,
        "run_qc",
        lambda **kwargs: QcReport(passed=True, checks=(), suspicious_timestamps=()),
    )


def test_render_runs_prepass_before_the_main_graph(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The pre-pass output becomes the input of the main FFmpeg pass."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    profile = _micro_cuts_profile(monkeypatch)
    render_request = request(tmp_path, source, profile.id)
    _install(monkeypatch, source)
    calls: list[tuple[Path, Path, str, bool]] = []

    def fake_ffmpeg(
        input_path: Path,
        temporary: Path,
        filter_complex: str,
        has_audio: bool,
        **_kwargs: object,
    ) -> None:
        calls.append((input_path, temporary, filter_complex, has_audio))
        temporary.write_bytes(b"rendered bytes")

    monkeypatch.setattr(service, "run_render_ffmpeg", fake_ffmpeg)

    assert service.run_render_request(render_request) == 0
    payload = read_result(render_request.result)

    assert payload["status"] == "completed"
    assert len(calls) == 2
    assert "trim=start=" in calls[0][2]
    assert calls[0][3] is True
    assert calls[1][0] == calls[0][1]
    assert calls[1][2] == "[0:v:0]null[vout];[0:a:0]anull[aout]"
    assert render_request.output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_prepass_failure_removes_every_temporary_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing pre-pass fails closed and leaves no temporary files behind."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    profile = _micro_cuts_profile(monkeypatch)
    render_request = request(tmp_path, source, profile.id)
    _install(monkeypatch, source)

    def fail_ffmpeg(
        input_path: Path,
        temporary: Path,
        filter_complex: str,
        has_audio: bool,
        **_kwargs: object,
    ) -> None:
        raise EngineError("ffmpeg_failed", "pre-pass failed")

    monkeypatch.setattr(service, "run_render_ffmpeg", fail_ffmpeg)

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "ffmpeg_failed"
    assert not render_request.output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_main_pass_failure_removes_the_prepass_temporary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing main pass removes the successful pre-pass temporary too."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    profile = _micro_cuts_profile(monkeypatch)
    render_request = request(tmp_path, source, profile.id)
    _install(monkeypatch, source)
    passes = 0

    def succeed_then_fail(
        input_path: Path,
        temporary: Path,
        filter_complex: str,
        has_audio: bool,
        **_kwargs: object,
    ) -> None:
        nonlocal passes
        passes += 1
        if passes == 1:
            temporary.write_bytes(b"prepass bytes")
            return
        raise EngineError("ffmpeg_failed", "main pass failed")

    monkeypatch.setattr(service, "run_render_ffmpeg", succeed_then_fail)

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert passes == 2
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "ffmpeg_failed"
    assert not render_request.output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []
