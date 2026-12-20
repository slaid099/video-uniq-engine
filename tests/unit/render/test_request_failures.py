"""Unit tests for permanent and retryable production render failures."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from tests.fixtures.profiles import TEST_EFFECT_NAME
from tests.unit.render.request_helpers import (
    install_success_mocks,
    media_info,
    read_result,
    request,
)

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render import ffmpeg_cmd, profile_families, qc_stage, service
from video_uniq_engine.render.profiles import PROFILE_REGISTRY, Profile
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.result.models import QcCheck, QcReport


def test_unknown_profile_is_permanent(tmp_path: Path) -> None:
    """An unregistered reserved profile fails before probing or FFmpeg."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    render_request = request(tmp_path, source, "uniq/missing/profile")

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "unknown_profile"
    assert payload["error"]["retryable"] is False
    assert payload["error"]["step"] == "validate"
    assert payload["input_path"] == str(source)
    assert payload["output_path"] == str(render_request.output)
    assert payload["repeat_command"] is not None
    assert not render_request.output.exists()


def test_profile_not_calibrated_is_permanent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A valid external id without approved families never probes or renders."""
    monkeypatch.setattr(profile_families, "FAMILIES", ())
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    render_request = request(tmp_path, source, "browser-42")

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "profile_not_calibrated"
    assert payload["error"]["retryable"] is False
    assert payload["error"]["step"] == "validate"
    assert payload["input_path"] == str(source)
    assert payload["output_path"] == str(render_request.output)
    assert payload["repeat_command"] is not None
    assert not render_request.output.exists()


def test_unknown_effect_is_permanent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A profile holding an unregistered effect is rejected, with a reason."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    install_success_mocks(monkeypatch, source)
    profile = Profile(
        id="test/broken",
        recipe_version="0" * 64,
        effects=(ProfileEffect(name="missing/effect", params={}),),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
    render_request = request(tmp_path, source, profile.id)

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert payload["error"]["code"] == "unknown_effect"
    assert payload["error"]["retryable"] is False
    assert payload["error"]["step"] == "plan"
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "unknown_effect"


def test_invalid_effect_parameters_are_permanent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A raw profile with invalid typed parameters fails as ``invalid_job``."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    install_success_mocks(monkeypatch, source)
    profile = Profile(
        id="test/invalid",
        recipe_version="0" * 64,
        effects=(ProfileEffect(name="segment_speed", params={"intensity_min": 0.0}),),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
    render_request = request(tmp_path, source, profile.id)

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert payload["error"]["code"] == "invalid_job"
    assert payload["error"]["retryable"] is False
    assert payload["error"]["step"] == "plan"
    assert payload["effects"][0]["reason"] == "invalid_job"


def test_ffmpeg_timeout_is_retryable(
    test_profile: Profile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A timeout leaves no output and is marked retryable."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    render_request = request(tmp_path, source, test_profile.id)
    install_success_mocks(monkeypatch, source)

    def timeout(
        args: list[str], *, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        raise EngineError("ffmpeg_timeout", "timed out")

    monkeypatch.setattr(ffmpeg_cmd, "run_ffmpeg", timeout)

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert payload["error"]["code"] == "ffmpeg_timeout"
    assert payload["error"]["retryable"] is True
    assert payload["error"]["step"] == "render"
    assert not render_request.output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_unreadable_output_is_a_retryable_ffmpeg_failure(
    test_profile: Profile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty or broken rendered file is retryable, never completed."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    render_request = request(tmp_path, source, test_profile.id)
    install_success_mocks(monkeypatch, source)

    def fail_probe(path: Path) -> MediaInfo:
        if path == source:
            return media_info(source)
        raise EngineError("probe_failed", "empty rendered file")

    monkeypatch.setattr(service, "probe_media", fail_probe)
    monkeypatch.setattr(qc_stage, "probe_media", fail_probe)

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert payload["error"]["code"] == "ffmpeg_failed"
    assert payload["error"]["retryable"] is True
    assert payload["error"]["step"] == "qc"
    assert not render_request.output.exists()


def test_qc_failure_is_retryable(
    test_profile: Profile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing QC report keeps the output unpublished and is retryable."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    render_request = request(tmp_path, source, test_profile.id)
    report = QcReport(
        passed=False,
        checks=(QcCheck(name="uniform_frames", status="fail", details="green"),),
        suspicious_timestamps=(0.5,),
    )
    install_success_mocks(monkeypatch, source, qc_report=report)

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert payload["error"]["code"] == "qc_failed"
    assert payload["error"]["retryable"] is True
    assert payload["error"]["step"] == "qc"
    assert payload["qc"]["passed"] is False
    assert payload["output_sha256"] is None
    assert not render_request.output.exists()


def test_existing_output_is_not_replaced(
    test_profile: Profile,
    tmp_path: Path,
) -> None:
    """An existing attempt output is a permanent failure and stays untouched."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    render_request = request(tmp_path, source, test_profile.id)
    render_request.output.write_bytes(b"user content")

    assert service.run_render_request(render_request) == 1
    payload = read_result(render_request.result)

    assert payload["error"]["code"] == "output_exists"
    assert payload["error"]["retryable"] is False
    assert payload["error"]["step"] == "validate"
    assert payload["input_path"] == str(source)
    assert payload["output_path"] == str(render_request.output)
    assert payload["repeat_command"] is not None
    assert render_request.output.read_bytes() == b"user content"


def test_service_contains_no_concrete_effect_names() -> None:
    """The orchestration module stays indifferent to effect identities."""
    source = Path(service.__file__).read_text(encoding="utf-8")

    assert "segment_speed" not in source
    assert TEST_EFFECT_NAME not in source
