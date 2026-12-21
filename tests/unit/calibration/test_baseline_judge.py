"""Unit tests for strict content-id verdict parsing and judge invocation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from tests.unit.calibration.baseline_support import JUDGE_VERSION, verdict

from video_uniq_engine.calibration.baseline_judge import (
    parse_judge_command,
    parse_verdict,
    run_judge,
)

_FAIL_SCRIPT = """# script
import json, os, sys, time
mode = os.environ.get('JUDGE_MODE', 'pass')
if mode == 'sleep':
    print('before timeout', flush=True)
    print('timeout err', file=sys.stderr, flush=True)
    time.sleep(5)
if mode == 'exit1':
    sys.exit(1)
if mode == 'exit2':
    sys.exit(2)
if mode == 'garbage':
    print('prefix ' + json.dumps({'schema_version': 1}))
    sys.exit(0)
if mode == 'badutf8':
    sys.stdout.buffer.write(bytes([255, 254]))
    sys.exit(0)
print(os.environ['JUDGE_PAYLOAD'])
"""


def _judge_cmd(tmp_path: Path) -> tuple[Path, list[str]]:
    """Write a configurable fake judge script and return its path and argv."""
    script = tmp_path / "judge.py"
    script.write_text(_FAIL_SCRIPT, encoding="utf-8")
    return script, [sys.executable, str(script)]


def _pair(tmp_path: Path) -> tuple[Path, Path]:
    """Create placeholder original and candidate files."""
    original = tmp_path / "original.mp4"
    candidate = tmp_path / "candidate.mp4"
    original.write_bytes(b"a")
    candidate.write_bytes(b"b")
    return original, candidate


def test_parse_judge_command() -> None:
    """Judge command strings split without shell interpretation."""
    assert parse_judge_command("content-id") == ["content-id"]
    assert parse_judge_command("python -m content_id") == ["python", "-m", "content_id"]
    with pytest.raises(ValueError):
        parse_judge_command("  ")
    with pytest.raises(ValueError):
        parse_judge_command("'unterminated")


def test_parse_verdict_accepts_passed_failed_and_unavailable() -> None:
    """Strict parsing accepts valid pass, failure-list and unavailable verdicts."""
    passed, error, code = parse_verdict(json.dumps(verdict(passed=True)))
    assert error is None and code is None
    assert passed is not None and passed["passed"] is True
    failures = [
        {"code": "video_fingerprint_match", "message": "video matched"},
        {"code": "audio_fingerprint_match", "message": "audio matched"},
    ]
    failed, error, _ = parse_verdict(json.dumps(verdict(passed=False, failures=failures)))
    assert error is None and failed is not None
    assert [failure["code"] for failure in failed["failures"]] == [
        "video_fingerprint_match",
        "audio_fingerprint_match",
    ]
    unavailable = verdict(
        passed=None,
        available=False,
        checked=False,
        reason="ffmpeg_not_available",
    )
    parsed, error, _ = parse_verdict(json.dumps(unavailable))
    assert error is None and parsed is not None
    assert parsed["available"] is False and parsed["passed"] is None


def test_parse_verdict_rejects_malformed_and_inconsistent_documents() -> None:
    """Missing versions, mismatched schemas, bad shapes and inconsistent flags fail."""
    missing = dict(verdict(passed=True))
    missing.pop("judge_version")
    assert parse_verdict(json.dumps(missing))[0] is None
    wrong_schema = {**verdict(passed=True), "schema_version": 2}
    assert parse_verdict(json.dumps(wrong_schema))[0] is None
    assert parse_verdict(json.dumps(verdict(passed=False, failures=[])))[0] is None
    contradiction = verdict(
        passed=True,
        failures=[{"code": "video_fingerprint_match", "message": "m"}],
    )
    assert parse_verdict(json.dumps(contradiction))[0] is None
    for raw in ("", "not json", "[]", "{} extra", '{"schema_version": 1}'):
        parsed, diagnostic, _ = parse_verdict(raw)
        assert parsed is None and diagnostic


def test_parse_verdict_requires_passed_reason_and_int_schema() -> None:
    """Missing passed/reason keys and float schema versions are rejected."""
    for field in ("passed", "reason"):
        payload = dict(verdict(passed=True))
        payload.pop(field)
        parsed, diagnostic, _ = parse_verdict(json.dumps(payload))
        assert parsed is None and diagnostic
    float_schema = {**verdict(passed=True), "schema_version": 1.0}
    assert parse_verdict(json.dumps(float_schema))[0] is None


def test_run_judge_classifies_pass_unverified_and_wrong_schema(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Judge verdicts map to passed/unverified/judge_error with version metadata."""
    _script, cmd = _judge_cmd(tmp_path)
    original, candidate = _pair(tmp_path)
    monkeypatch.setenv("JUDGE_MODE", "pass")
    monkeypatch.setenv("JUDGE_PAYLOAD", json.dumps(verdict(passed=True)))
    result = run_judge(cmd, original, candidate, timeout_s=5.0)
    assert result.status == "passed"
    assert result.verdict is not None and result.verdict["judge_version"] == JUDGE_VERSION
    unavailable = verdict(
        passed=None,
        available=False,
        checked=False,
        reason="ffmpeg_not_available",
    )
    monkeypatch.setenv("JUDGE_PAYLOAD", json.dumps(unavailable))
    result = run_judge(cmd, original, candidate, timeout_s=5.0)
    assert result.status == "unverified"
    assert result.verdict is not None and result.verdict["reason"] == "ffmpeg_not_available"
    wrong = {**verdict(passed=True), "schema_version": 2}
    monkeypatch.setenv("JUDGE_PAYLOAD", json.dumps(wrong))
    result = run_judge(cmd, original, candidate, timeout_s=5.0)
    assert result.status == "judge_error"
    assert result.verdict is not None and result.verdict["schema_version"] == 2
    assert result.to_item_fields()["judge_version"] == JUDGE_VERSION


def test_run_judge_classifies_null_passed_and_unchecked_as_unverified(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Available judge with passed=null or checked=false is unverified."""
    _script, cmd = _judge_cmd(tmp_path)
    original, candidate = _pair(tmp_path)
    monkeypatch.setenv("JUDGE_MODE", "pass")
    cases = [
        verdict(passed=None),
        {**verdict(passed=True), "checked": False},
    ]
    for payload in cases:
        monkeypatch.setenv("JUDGE_PAYLOAD", json.dumps(payload))
        result = run_judge(cmd, original, candidate, timeout_s=5.0)
        assert result.status == "unverified"
        assert result.verdict is not None


def test_run_judge_errors_timeout_and_missing_executable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exit 1/2, garbage output, timeout and missing binary map to judge_error."""
    _script, cmd = _judge_cmd(tmp_path)
    original, candidate = _pair(tmp_path)
    for mode in ("exit1", "exit2", "garbage", "badutf8"):
        monkeypatch.setenv("JUDGE_MODE", mode)
        result = run_judge(cmd, original, candidate, timeout_s=5.0)
        assert result.status == "judge_error", mode
        assert result.error
    monkeypatch.setenv("JUDGE_MODE", "sleep")
    result = run_judge(cmd, original, candidate, timeout_s=0.5)
    assert result.status == "judge_error" and result.exit_code is None
    fields = result.to_item_fields()
    assert "before timeout" in fields["stdout"] and "before timeout" in result.stdout
    assert "timeout err" in fields["stderr"] and "timeout err" in result.stderr
    result = run_judge([str(tmp_path / "missing")], original, candidate, timeout_s=1.0)
    assert result.status == "judge_error"
    assert "could not be started" in str(result.error)
