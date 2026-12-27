"""Unit tests for render orchestration, validation and atomic writes."""

from __future__ import annotations

import hashlib
import json
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
from tests.unit.render.request_helpers import install_success_mocks
from tests.unit.render.request_helpers import request as build_request

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render import ffmpeg_cmd, publish, qc_stage, service, validate
from video_uniq_engine.render.context import _RunContext
from video_uniq_engine.render.ffmpeg_cmd import render_ffmpeg_args
from video_uniq_engine.render.profiles import LEGACY_PROFILE_ID, PROFILE_REGISTRY, build_profile
from video_uniq_engine.schemas.job.models import ProfileEffect, SegmentSpeedParams
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import OutputColor
from video_uniq_engine.schemas.result.models import QcCheck, QcReport, RenderResult


def _job_payload(input_path: Path, output_path: Path, **overrides: Any) -> dict[str, Any]:
    """Build a complete valid job payload with absolute paths."""
    payload: dict[str, Any] = {
        "schema_version": 1,
        "input": str(input_path),
        "output": str(output_path),
        "seed": 42,
        "recipe": {
            "effects": [
                {
                    "name": "segment_speed",
                    "params": {
                        "intensity_min": 0.04,
                        "intensity_max": 0.08,
                        "factor_min": 0.96,
                        "factor_max": 1.04,
                        "distribution": "uniform",
                    },
                }
            ]
        },
    }
    payload.update(overrides)
    return payload


def _write_job(path: Path, input_path: Path, output_path: Path, **overrides: Any) -> Path:
    """Write a valid job document to disk."""
    path.write_text(
        json.dumps(_job_payload(input_path, output_path, **overrides)), encoding="utf-8"
    )
    return path


def _media_info(
    path: Path,
    *,
    duration: float = 2.0,
    width: int = 320,
    height: int = 240,
    fps: float = 30.0,
    nominal_fps: float = 30.0,
    video_duration: float | None = 2.0,
    audio_duration: float | None = 1.98,
    video_streams: int = 1,
    audio_streams: int = 1,
    other_streams: int = 0,
) -> MediaInfo:
    """Build media info for a mocked probe."""
    return MediaInfo(
        path=path,
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        nominal_fps=nominal_fps,
        video_duration=video_duration,
        audio_duration=audio_duration,
        video_streams=video_streams,
        audio_streams=audio_streams,
        other_streams=other_streams,
    )


def _completed() -> subprocess.CompletedProcess[bytes]:
    """Build a successful completed process."""
    return subprocess.CompletedProcess(args=["ffmpeg"], returncode=0, stdout=b"", stderr=b"")


def _read_result(path: Path) -> dict[str, Any]:
    """Read a result document from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def _install_success_mocks(
    monkeypatch: pytest.MonkeyPatch,
    input_path: Path,
    *,
    qc_report: QcReport | None = None,
) -> None:
    """Install successful probe, FFmpeg and QC fakes for one job."""
    rendered = _media_info(input_path)
    report = qc_report or QcReport(passed=True, checks=(), suspicious_timestamps=())

    def probe(path: Path) -> MediaInfo:
        if path == input_path:
            return rendered
        return _media_info(path)

    def fake_ffmpeg(
        args: list[str], *, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        Path(args[-1]).write_bytes(b"rendered bytes")
        return _completed()

    monkeypatch.setattr(service, "ffmpeg_version", lambda: "7.0.2-test")
    monkeypatch.setattr(service, "probe_media", probe)
    monkeypatch.setattr(qc_stage, "probe_media", probe)
    monkeypatch.setattr(ffmpeg_cmd, "run_ffmpeg", fake_ffmpeg)
    monkeypatch.setattr(qc_stage, "run_qc", lambda **kwargs: report)


def test_load_job_reads_a_valid_document(tmp_path: Path) -> None:
    """A valid job document becomes an immutable model."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source")
    job_path = _write_job(tmp_path / "job.json", source, tmp_path / "output.mp4")

    job = validate.load_job(job_path)

    assert job.seed == 42
    assert job.input == source
    assert job.recipe.effects[0].name == "segment_speed"


def test_load_job_rejects_missing_file(tmp_path: Path) -> None:
    """A missing job file is a clear failure."""
    with pytest.raises(EngineError) as excinfo:
        validate.load_job(tmp_path / "missing.json")

    assert excinfo.value.code == "job_not_found"


def test_load_job_rejects_invalid_json(tmp_path: Path) -> None:
    """Broken JSON is reported without a traceback."""
    path = tmp_path / "job.json"
    path.write_text("{", encoding="utf-8")

    with pytest.raises(EngineError) as excinfo:
        validate.load_job(path)

    assert excinfo.value.code == "invalid_job"


def test_load_job_reports_schema_errors(tmp_path: Path) -> None:
    """Schema violations name the offending field."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source")
    path = _write_job(
        tmp_path / "job.json",
        source,
        tmp_path / "output.mp4",
        seed=1.5,
    )

    with pytest.raises(EngineError) as excinfo:
        validate.load_job(path)

    assert excinfo.value.code == "invalid_job"
    assert "seed" in excinfo.value.message


def test_load_job_wraps_read_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unreadable job file becomes ``job_unreadable``."""
    path = tmp_path / "job.json"
    path.write_text("{}", encoding="utf-8")

    def fail_read(self: Path, encoding: str = "utf-8") -> str:
        raise PermissionError(13, "denied")

    monkeypatch.setattr(Path, "read_text", fail_read)

    with pytest.raises(EngineError) as excinfo:
        validate.load_job(path)

    assert excinfo.value.code == "job_unreadable"


def test_validate_paths_accepts_a_fresh_target(tmp_path: Path) -> None:
    """A new output and a new result next to an existing input are valid."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source")
    job_path = _write_job(tmp_path / "job.json", source, tmp_path / "output.mp4")

    validate.validate_paths(validate.load_job(job_path), tmp_path / "result.json")


@pytest.mark.parametrize(
    ("setup", "code"),
    [
        ("missing_input", "input_not_found"),
        ("missing_output_dir", "output_directory_missing"),
        ("existing_output", "output_exists"),
        ("same_path", "same_path"),
        ("existing_result", "result_exists"),
        ("missing_result_dir", "result_directory_missing"),
        ("result_conflict", "result_conflict"),
    ],
)
def test_validate_paths_rejects_unsafe_targets(
    tmp_path: Path,
    setup: str,
    code: str,
) -> None:
    """Unsafe paths fail before FFmpeg and never overwrite user files."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "output.mp4"
    result = tmp_path / "result.json"
    job_input = source

    if setup == "missing_input":
        job_input = tmp_path / "missing.mp4"
    elif setup == "missing_output_dir":
        output = tmp_path / "missing" / "output.mp4"
    elif setup == "existing_output":
        output.write_bytes(b"existing")
    elif setup == "same_path":
        output = source
    elif setup == "existing_result":
        result.write_text("existing", encoding="utf-8")
    elif setup == "missing_result_dir":
        result = tmp_path / "missing" / "result.json"
    elif setup == "result_conflict":
        result = output

    job_path = _write_job(tmp_path / "job.json", job_input, output)
    job = validate.load_job(job_path)

    with pytest.raises(EngineError) as excinfo:
        validate.validate_paths(job, result)

    assert excinfo.value.code == code


def test_validate_source_accepts_supported_media() -> None:
    """One even video stream with optional audio is supported."""
    source = _media_info(Path("input.mp4"))

    validate.validate_source(source)


def test_validate_source_allows_odd_media_for_geometry_effects() -> None:
    """A geometry-normalizing profile may accept an odd source frame."""
    source = _media_info(Path("input.mp4"), width=321, height=241)

    validate.validate_source(source, allow_odd=True)


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"video_streams": 0}, "unsupported_streams"),
        ({"video_streams": 2}, "unsupported_streams"),
        ({"audio_streams": 2}, "unsupported_streams"),
        ({"other_streams": 1}, "unsupported_streams"),
        ({"width": 321}, "odd_dimensions"),
        ({"height": 241}, "odd_dimensions"),
        ({"duration": 0.0, "video_duration": 0.0}, "invalid_video"),
    ],
)
def test_validate_source_rejects_unsupported_media(
    overrides: dict[str, Any],
    code: str,
) -> None:
    """Unsupported streams, odd sizes and empty timelines fail before render."""
    source = _media_info(Path("input.mp4"), **overrides)

    with pytest.raises(EngineError) as excinfo:
        validate.validate_source(source)

    assert excinfo.value.code == code


def test_sha256_file_matches_hashlib(tmp_path: Path) -> None:
    """The digest is a standard SHA-256 of the file bytes."""
    path = tmp_path / "payload.bin"
    path.write_bytes(b"deterministic")

    assert publish.sha256_file(path) == hashlib.sha256(b"deterministic").hexdigest()


def test_sha256_file_reports_read_errors(tmp_path: Path) -> None:
    """A directory is not a readable file."""
    with pytest.raises(EngineError) as excinfo:
        publish.sha256_file(tmp_path)

    assert excinfo.value.code == "read_failed"


def test_write_result_is_exclusive(tmp_path: Path) -> None:
    """An existing result file is never replaced."""
    path = tmp_path / "result.json"
    path.write_text("original", encoding="utf-8")
    result = _build_result()

    with pytest.raises(EngineError) as excinfo:
        publish.write_result(path, result)

    assert excinfo.value.code == "result_exists"
    assert path.read_text(encoding="utf-8") == "original"
    assert list(tmp_path.glob("*.tmp.json")) == []


def test_write_result_wraps_unserializable_payload(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A non-JSON payload fails without leaving a temporary file."""
    monkeypatch.setattr(publish, "create_json_temp", lambda target: target.with_suffix(".tmp"))

    with pytest.raises(EngineError) as excinfo:
        publish.write_json_exclusive(tmp_path / "result.json", {"bad": object()})

    assert excinfo.value.code == "result_write_failed"
    assert list(tmp_path.glob("*.tmp")) == []


def test_create_temp_failure_is_reported(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failure to create a temporary render is a clear engine error."""

    def fail(*args: object, **kwargs: object) -> tuple[int, str]:
        raise OSError("no space")

    monkeypatch.setattr(publish.tempfile, "mkstemp", fail)

    with pytest.raises(EngineError) as excinfo:
        publish.create_temp(tmp_path / "output.mp4")

    assert excinfo.value.code == "temp_create_failed"


def test_create_json_temp_failure_is_reported(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failure to create a result temporary is a result write error."""

    def fail(*args: object, **kwargs: object) -> tuple[int, str]:
        raise OSError("no space")

    monkeypatch.setattr(publish.tempfile, "mkstemp", fail)

    with pytest.raises(EngineError) as excinfo:
        publish.create_json_temp(tmp_path / "result.json")

    assert excinfo.value.code == "result_write_failed"


def test_publish_reports_generic_os_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Permission failures while publishing use the supplied failure code."""

    def fail(source: Path, target: Path) -> None:
        raise PermissionError("denied")

    monkeypatch.setattr(publish.os, "link", fail)

    with pytest.raises(EngineError) as excinfo:
        publish.publish_exclusive(
            tmp_path / "temp",
            tmp_path / "target",
            exists_code="output_exists",
            failure_code="output_write_failed",
        )

    assert excinfo.value.code == "output_write_failed"


def test_render_args_map_video_and_audio_to_the_filter_graph(tmp_path: Path) -> None:
    """The one FFmpeg command maps both graph outputs and writes the temp path."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source")
    temporary = tmp_path / "temp.mp4"

    args = render_ffmpeg_args(source, temporary, "graph", has_audio=True)

    assert args[-1] == str(temporary)
    assert args[args.index("-filter_complex") + 1] == "graph"
    assert args.count("[vout]") == 1

    def mapped(selector: str) -> bool:
        index = args.index(selector)
        return args[index - 1] == "-map"

    assert mapped("[vout]") is True
    assert mapped("[aout]") is True
    assert args[args.index("-fps_mode") + 1] == "vfr"


def test_render_args_default_to_the_canonical_color_contract(tmp_path: Path) -> None:
    """Without a profile override the output is yuv420p, tv and BT.709."""
    args = render_ffmpeg_args(tmp_path / "input.mp4", tmp_path / "temp.mp4", "graph", True)

    assert args[args.index("-pix_fmt") + 1] == "yuv420p"
    assert args[args.index("-color_range") + 1] == "tv"
    assert args[args.index("-colorspace") + 1] == "bt709"
    assert args[args.index("-color_primaries") + 1] == "bt709"
    assert args[args.index("-color_trc") + 1] == "bt709"


def test_render_args_honor_an_explicit_output_color(tmp_path: Path) -> None:
    """A profile override reaches both encoder tags and QC expectations."""
    color = OutputColor(pixel_format="yuv444p", color_range="pc", colorspace="smpte170m")

    args = render_ffmpeg_args(
        tmp_path / "input.mp4",
        tmp_path / "temp.mp4",
        "graph",
        True,
        output_color=color,
    )

    assert args[args.index("-pix_fmt") + 1] == "yuv444p"
    assert args[args.index("-color_range") + 1] == "pc"
    assert args[args.index("-colorspace") + 1] == "smpte170m"


def test_render_args_omit_audio_for_a_silent_source(tmp_path: Path) -> None:
    """A silent job maps video only and never sets an audio codec."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source")
    args = render_ffmpeg_args(source, tmp_path / "temp.mp4", "graph", has_audio=False)

    assert "[aout]" not in args
    assert "-c:a" not in args


def test_run_render_completes_a_job(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A successful job publishes the output and writes a complete result."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    job_path = _write_job(tmp_path / "job.json", source, output)
    _install_success_mocks(monkeypatch, source)
    monkeypatch.delenv("VIDEO_UNIQ_ENGINE_COMMIT", raising=False)

    assert service.run_render(job_path, result_path) == 0
    payload = _read_result(result_path)

    assert payload["status"] == "completed"
    assert payload["schema_version"] == 2
    assert payload["profile"] == LEGACY_PROFILE_ID
    assert payload["seed"] == 42
    assert payload["engine_commit"] == "unknown"
    assert payload["input_path"] == str(source)
    assert payload["output_path"] == str(output)
    assert payload["repeat_command"] == shlex.join(
        [
            "video-uniq-engine",
            "render",
            "--job",
            str(job_path),
            "--result",
            str(result_path),
        ]
    )
    assert payload["qc"]["passed"] is True
    assert payload["segments"]
    assert payload["filter_complex"]
    assert payload["effects"][0]["name"] == "segment_speed"
    assert payload["source_sha256"] == hashlib.sha256(b"source bytes").hexdigest()
    assert payload["output_sha256"] == hashlib.sha256(b"rendered bytes").hexdigest()
    assert output.read_bytes() == b"rendered bytes"
    assert source.read_bytes() == b"source bytes"
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_run_render_strips_setpts_fps_for_ffmpeg8(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FFmpeg 8 gets ``strip_fps`` so scaled timestamps keep every frame."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    job_path = _write_job(tmp_path / "job.json", source, output)
    _install_success_mocks(monkeypatch, source)
    monkeypatch.setattr(service, "ffmpeg_version", lambda: "8.0.1-test")

    assert service.run_render(job_path, result_path) == 0
    payload = _read_result(result_path)

    assert payload["filter_complex"].count(":strip_fps=1") == len(payload["segments"])


def test_run_render_removes_temp_when_ffmpeg_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A partial temporary file is deleted and no output is published."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    job_path = _write_job(tmp_path / "job.json", source, output)
    _install_success_mocks(monkeypatch, source)

    def fail(
        args: list[str], *, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        Path(args[-1]).write_bytes(b"partial")
        raise EngineError("ffmpeg_failed", "encoder exploded")

    monkeypatch.setattr(ffmpeg_cmd, "run_ffmpeg", fail)

    assert service.run_render(job_path, result_path) == 1
    payload = _read_result(result_path)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "ffmpeg_failed"
    assert payload["error"]["step"] == "render"
    assert payload["input_path"] == str(source)
    assert payload["output_path"] == str(output)
    assert payload["repeat_command"] == shlex.join(
        [
            "video-uniq-engine",
            "render",
            "--job",
            str(job_path),
            "--result",
            str(result_path),
        ]
    )
    assert payload["segments"]
    assert payload["filter_complex"]
    assert not output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_run_render_does_not_publish_when_qc_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing QC report removes the temp and never creates the output."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    job_path = _write_job(tmp_path / "job.json", source, output)
    report = QcReport(
        passed=False,
        checks=(QcCheck(name="uniform_frames", status="fail", details="green"),),
        suspicious_timestamps=(0.5,),
    )
    _install_success_mocks(monkeypatch, source, qc_report=report)

    assert service.run_render(job_path, result_path) == 1
    payload = _read_result(result_path)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "qc_failed"
    assert payload["error"]["step"] == "qc"
    assert payload["qc"]["passed"] is False
    assert payload["output_sha256"] is None
    assert not output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_run_render_turns_unexpected_errors_into_a_failed_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unexpected exception still yields a failure document and exit code 1."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    job_path = _write_job(tmp_path / "job.json", source, output)
    monkeypatch.setattr(service, "ffmpeg_version", lambda: "7.0.2-test")

    def explode(path: Path) -> MediaInfo:
        raise RuntimeError("probe crashed")

    monkeypatch.setattr(service, "probe_media", explode)

    assert service.run_render(job_path, result_path) == 1
    payload = _read_result(result_path)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "internal_error"
    assert payload["error"]["step"] == "internal"
    assert payload["engine_commit"]
    assert payload["input_path"] == str(source)
    assert payload["output_path"] == str(output)
    assert payload["repeat_command"] is not None


def test_run_render_rejects_existing_output_without_touching_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repeated run with an existing output is rejected, not overwritten."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    output.write_bytes(b"user content")
    result_path = tmp_path / "result.json"
    job_path = _write_job(tmp_path / "job.json", source, output)
    monkeypatch.setattr(service, "ffmpeg_version", lambda: "7.0.2-test")

    assert service.run_render(job_path, result_path) == 1
    payload = _read_result(result_path)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "output_exists"
    assert payload["error"]["step"] == "validate"
    assert payload["repeat_command"] is not None
    assert output.read_bytes() == b"user content"


def test_run_render_never_overwrites_an_existing_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An existing result stays exactly as the user left it."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    result_path.write_text("user result", encoding="utf-8")
    job_path = _write_job(tmp_path / "job.json", source, output)
    monkeypatch.setattr(service, "ffmpeg_version", lambda: "7.0.2-test")

    assert service.run_render(job_path, result_path) == 1
    assert result_path.read_text(encoding="utf-8") == "user result"
    assert not output.exists()


def test_run_render_removes_output_when_result_write_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A published output is rolled back if the success result cannot be written."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    job_path = _write_job(tmp_path / "job.json", source, output)
    _install_success_mocks(monkeypatch, source)

    def fail_write(path: Path, result: object) -> None:
        raise EngineError("result_write_failed", "disk full")

    monkeypatch.setattr(service, "write_result", fail_write)

    assert service.run_render(job_path, result_path) == 1
    assert not output.exists()
    assert not result_path.exists()


def test_discard_output_ignores_removal_errors(tmp_path: Path) -> None:
    """Cleanup failures are logged and never mask the original failure."""
    job = validate.load_job(
        _write_job(tmp_path / "job.json", tmp_path / "input.mp4", tmp_path / "output.mp4")
    )
    context = _RunContext(
        result_path=tmp_path / "result.json",
        started=0.0,
        job=job,
        output_published=True,
        segments=None,
    )
    context.job = job.model_copy(update={"output": tmp_path})

    service._discard_published_output(context)

    assert context.output_published is False


def _build_result() -> RenderResult:
    """Build a minimal valid completed v2 result for atomic write tests."""
    params = SegmentSpeedParams().model_dump()
    return RenderResult.model_validate(
        {
            "schema_version": 2,
            "status": "completed",
            "engine_version": "0.1.0",
            "engine_commit": "unknown",
            "input_path": "/tmp/input.mp4",
            "output_path": "/tmp/output.mp4",
            "repeat_command": (
                "video-uniq-engine render --job /tmp/job.json --result /tmp/result.json"
            ),
            "ffmpeg_version": "7.0.2",
            "profile": LEGACY_PROFILE_ID,
            "recipe_version": "c" * 64,
            "copy_index": 0,
            "attempt": 0,
            "seed": 1,
            "source_sha256": "a" * 64,
            "output_sha256": "b" * 64,
            "duration_before": 1.0,
            "duration_after": 1.0,
            "expected_duration": 1.0,
            "segments": [{"start": 0.0, "end": 1.0, "speed": 1.0}],
            "filter_complex": "graph",
            "params": params,
            "effects": [
                {
                    "name": "segment_speed",
                    "params": params,
                    "applied": True,
                    "reason": None,
                }
            ],
            "qc": {"passed": True, "checks": [], "suspicious_timestamps": []},
            "timings_ms": {"probe": 0, "render": 0, "qc": 0, "total": 0},
        }
    )


def test_run_render_rejects_an_oversize_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An output_size failure raises its own permanent code and publishes nothing."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    job_path = _write_job(tmp_path / "job.json", source, output)
    details = (
        "actual 2000 B, source 1000 B, max 50000000 B (default), "
        "limit 2000 B, ratio 2.000x, cap_hit True"
    )
    report = QcReport(
        passed=False,
        checks=(
            QcCheck(
                name="output_size",
                status="fail",
                details=details,
                reason="output_too_large",
                metrics={"actual_size_bytes": 2000, "limit_bytes": 2000},
            ),
        ),
        suspicious_timestamps=(),
    )
    _install_success_mocks(monkeypatch, source, qc_report=report)

    assert service.run_render(job_path, result_path) == 1
    payload = _read_result(result_path)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "output_too_large"
    assert payload["error"]["step"] == "qc"
    assert payload["error"]["retryable"] is False
    assert "actual 2000 B" in payload["error"]["message"]
    assert payload["output_sha256"] is None
    assert not output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_run_render_rejects_an_unreadable_output_size(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing size is a permanent size failure, not a generic QC failure."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    output = tmp_path / "output.mp4"
    result_path = tmp_path / "result.json"
    job_path = _write_job(tmp_path / "job.json", source, output)
    report = QcReport(
        passed=False,
        checks=(
            QcCheck(
                name="output_size",
                status="fail",
                details="actual None B, source 1000 B",
                reason="output_size_unreadable",
            ),
        ),
        suspicious_timestamps=(),
    )
    _install_success_mocks(monkeypatch, source, qc_report=report)

    assert service.run_render(job_path, result_path) == 1
    payload = _read_result(result_path)

    assert payload["error"]["code"] == "output_size_unreadable"
    assert payload["error"]["step"] == "qc"
    assert payload["error"]["retryable"] is False
    assert not output.exists()


def test_repeat_command_includes_only_an_external_cap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The replay command carries the cap only when the caller passed one."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    profile = build_profile(
        "test/cap-repeat",
        (ProfileEffect(name="encoding", params={"crf_min": 23, "crf_max": 23}),),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
    install_success_mocks(monkeypatch, source)

    default_request = build_request(tmp_path, source, profile.id, stem="default")
    assert service.run_render_request(default_request) == 0
    default_payload = _read_result(default_request.result)

    capped_request = build_request(
        tmp_path,
        source,
        profile.id,
        stem="capped",
        max_output_bytes=1_000_000,
    )
    assert service.run_render_request(capped_request) == 0
    capped_payload = _read_result(capped_request.result)

    assert "--max-output-bytes" not in default_payload["repeat_command"]
    assert "--max-output-bytes 1000000" in capped_payload["repeat_command"]
