"""External ``content-id`` judge invocation and strict verdict parsing."""

from __future__ import annotations

import json
import shlex
import subprocess
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

JUDGE_SCHEMA_VERSION = 1
_FAILURE_SCHEMA_VERSION = "judge_schema_version"
_FAILURE_MALFORMED = "judge_malformed_verdict"


@dataclass(frozen=True)
class JudgeOutcome:
    """Result of one judge invocation, including its parsed verdict."""

    status: str
    exit_code: int | None
    verdict: dict[str, Any] | None
    error: str | None
    stdout: str
    stderr: str
    timings_ms: float

    def to_item_fields(self) -> dict[str, Any]:
        """Return the JSON item fields for a comparison."""
        verdict = self.verdict or {}
        return {
            "schema_version": verdict.get("schema_version"),
            "judge_version": verdict.get("judge_version"),
            "available": verdict.get("available"),
            "checked": verdict.get("checked"),
            "passed": verdict.get("passed"),
            "failures": verdict.get("failures", []),
            "reason": verdict.get("reason"),
            "exit_code": self.exit_code,
            "status": self.status,
            "error": self.error,
            "stdout": self.stdout,
            "stderr": self.stderr,
        }


def parse_judge_command(cmd: str) -> list[str]:
    """Split a ``--judge-cmd`` string into argv without a shell."""
    argv = shlex.split(cmd)
    if not argv:
        raise ValueError("judge command must not be empty")
    return argv


def build_judge_argv(
    judge_cmd: Sequence[str],
    original: Path,
    candidate: Path,
) -> list[str]:
    """Build the argv for a ``content-id judge`` invocation without a shell."""
    return [
        *judge_cmd,
        "judge",
        "--original",
        str(original.resolve()),
        "--candidate",
        str(candidate.resolve()),
        "--json",
    ]


def _malformed(message: str) -> tuple[None, str, str | None]:
    """Return a parse failure marker with the diagnostic message."""
    return None, message, _FAILURE_MALFORMED


def _parse_failures(raw: Any) -> tuple[list[dict[str, str]] | None, str | None]:
    """Validate failure entries and normalize them to code/message pairs."""
    if not isinstance(raw, list):
        return None, "failures must be a list"
    normalized: list[dict[str, str]] = []
    for failure in raw:
        if not isinstance(failure, dict):
            return None, "failure entries must be objects"
        code = failure.get("code")
        message = failure.get("message")
        if not isinstance(code, str) or not code or not isinstance(message, str):
            return None, "failure entries require string code and message"
        normalized.append({"code": code, "message": message})
    return normalized, None


def _parse_header(payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """Validate core verdict fields other than ``failures``."""
    schema_version = payload.get("schema_version")
    if type(schema_version) is not int or schema_version != JUDGE_SCHEMA_VERSION:
        return (
            None,
            f"unsupported judge schema_version: {schema_version!r}",
            _FAILURE_SCHEMA_VERSION,
        )
    judge_version = payload.get("judge_version")
    if not isinstance(judge_version, str) or not judge_version:
        return _malformed("judge_version must be a non-empty string")
    available = payload.get("available")
    checked = payload.get("checked")
    if not isinstance(available, bool):
        return _malformed("available must be a boolean")
    if not isinstance(checked, bool):
        return _malformed("checked must be a boolean")
    if "passed" not in payload:
        return _malformed("passed is required")
    passed = payload["passed"]
    if passed is not None and not isinstance(passed, bool):
        return _malformed("passed must be a boolean or null")
    if "reason" not in payload:
        return _malformed("reason is required")
    reason = payload["reason"]
    if reason is not None and not isinstance(reason, str):
        return _malformed("reason must be a string or null")
    verdict = {
        "schema_version": schema_version,
        "judge_version": judge_version,
        "available": available,
        "checked": checked,
        "passed": passed,
        "reason": reason,
    }
    return verdict, None, None


def parse_verdict(stdout: str) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """Validate one JSON verdict document from ``content-id judge --json``."""
    text = stdout.strip()
    if not text:
        return _malformed("judge produced empty stdout")
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        return _malformed(f"judge stdout is not valid JSON: {exc}")
    if not isinstance(payload, dict):
        return _malformed("judge stdout is not a JSON object")
    verdict, error, code = _parse_header(payload)
    if verdict is None:
        return None, error, code
    failures, failure_error = _parse_failures(payload.get("failures"))
    if failures is None:
        return _malformed(str(failure_error))
    if verdict["passed"] is False and not failures:
        return _malformed("passed=false requires at least one failure")
    if verdict["passed"] is True and failures:
        return _malformed("passed=true must not carry failures")
    verdict["failures"] = failures
    return verdict, None, None


def _partial_failures(raw: Any) -> list[dict[str, str]]:
    """Salvage failure entries that still have string code and message."""
    failures: list[dict[str, str]] = []
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, dict):
                code = entry.get("code")
                message = entry.get("message")
                if isinstance(code, str) and isinstance(message, str):
                    failures.append({"code": code, "message": message})
    return failures


def _partial_verdict(stdout: str) -> dict[str, Any] | None:
    """Salvage observed version metadata from an otherwise invalid verdict."""
    try:
        raw = json.loads(stdout.strip())
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    schema = raw.get("schema_version")
    if type(schema) is not int:
        schema = None
    judge_version = raw.get("judge_version")
    if not isinstance(judge_version, str):
        judge_version = None
    available = raw.get("available")
    if not isinstance(available, bool):
        available = None
    checked = raw.get("checked")
    if not isinstance(checked, bool):
        checked = None
    passed = raw.get("passed")
    if passed is not None and not isinstance(passed, bool):
        passed = None
    reason = raw.get("reason")
    if reason is not None and not isinstance(reason, str):
        reason = None
    return {
        "schema_version": schema,
        "judge_version": judge_version,
        "available": available,
        "checked": checked,
        "passed": passed,
        "failures": _partial_failures(raw.get("failures")),
        "reason": reason,
    }


def _classify(verdict: dict[str, Any]) -> str:
    """Derive the measurement status from a validated verdict."""
    if not verdict["available"] or not verdict["checked"] or verdict["passed"] is None:
        return "unverified"
    return "passed" if verdict["passed"] else "failed"


def _outcome_from_completion(
    completed: subprocess.CompletedProcess[str],
    timings: float,
) -> JudgeOutcome:
    """Classify a finished judge process by exit code and parsed verdict."""
    if completed.returncode != 0:
        return JudgeOutcome(
            status="judge_error",
            exit_code=completed.returncode,
            verdict=None,
            error=f"judge exited with code {completed.returncode}",
            stdout=completed.stdout,
            stderr=completed.stderr,
            timings_ms=timings,
        )
    verdict, error, _code = parse_verdict(completed.stdout)
    if verdict is None:
        return JudgeOutcome(
            status="judge_error",
            exit_code=completed.returncode,
            verdict=_partial_verdict(completed.stdout),
            error=error,
            stdout=completed.stdout,
            stderr=completed.stderr,
            timings_ms=timings,
        )
    return JudgeOutcome(
        status=_classify(verdict),
        exit_code=completed.returncode,
        verdict=verdict,
        error=None,
        stdout=completed.stdout,
        stderr=completed.stderr,
        timings_ms=timings,
    )


def run_judge(
    judge_cmd: Sequence[str],
    original: Path,
    candidate: Path,
    *,
    timeout_s: float = 120.0,
) -> JudgeOutcome:
    """Run ``content-id judge`` for a pair and classify the verdict."""
    argv = build_judge_argv(judge_cmd, original, candidate)
    started = time.perf_counter()
    try:
        completed = subprocess.run(  # noqa: S603 - argv list without shell
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = (time.perf_counter() - started) * 1000.0
        stdout = exc.stdout if isinstance(exc.stdout, str) else ""
        stderr = exc.stderr if isinstance(exc.stderr, str) else ""
        return JudgeOutcome(
            status="judge_error",
            exit_code=None,
            verdict=None,
            error=f"judge timed out after {timeout_s:g}s",
            stdout=stdout,
            stderr=stderr,
            timings_ms=round(elapsed, 3),
        )
    except OSError as exc:
        elapsed = (time.perf_counter() - started) * 1000.0
        return JudgeOutcome(
            status="judge_error",
            exit_code=None,
            verdict=None,
            error=f"judge could not be started: {exc}",
            stdout="",
            stderr="",
            timings_ms=round(elapsed, 3),
        )
    elapsed = (time.perf_counter() - started) * 1000.0
    return _outcome_from_completion(completed, round(elapsed, 3))
