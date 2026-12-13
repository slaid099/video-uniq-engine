"""Parametric objective sweep of every registered effect."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.effect_matrix import EFFECT_NAMES, SweepCase, sweep_cases
from tests.integration.render.wave_helpers import read_result, render

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.render.profiles import Profile

pytestmark = pytest.mark.integration

_ALLOWED_SKIPS = {
    "audio_metrics_unavailable",
    "cropdetect_unavailable",
    "duration_mismatch",
    "frame_sampling_unavailable",
    "frame_too_small",
    "insufficient_frames",
    "no_audio_expected",
    "no_audio_stream",
    "psnr_unavailable",
    "ssim_unavailable",
    "static_source",
    "time_map_required",
    "vmaf_model_unavailable",
    "vmaf_unavailable",
}
_MAX_ATTEMPTS = 16


def test_matrix_covers_every_registry_effect_once() -> None:
    """The matrix must list exactly 57 effects plus aspect_ratio_fill."""
    assert len(EFFECT_NAMES) == 58
    assert len(set(EFFECT_NAMES)) == 58
    assert set(EFFECT_NAMES) == set(EFFECT_REGISTRY)
    assert "aspect_ratio_fill" in EFFECT_NAMES
    assert len(EFFECT_REGISTRY) == 58


@pytest.mark.parametrize(
    "case",
    sweep_cases(),
    ids=lambda case: f"{case.effect}-{case.mode}",
)
def test_effect_sweep(
    case: SweepCase,
    request: pytest.FixtureRequest,
    build_sweep_profile: Any,
    tmp_path: Path,
) -> None:
    """Render one parameter vector and require an applied, technically clean result."""
    profile: Profile = build_sweep_profile(case)
    source = request.getfixturevalue(case.fixture)
    payload = _render_active(source, tmp_path, profile, case)
    record = sweep_record(payload, case, _attempt(payload))
    assert record["status"] == "pass", record
    assert not _disallowed_skips(record), record


def sweep_record(payload: dict[str, Any], case: SweepCase, attempt: int) -> dict[str, Any]:
    """Build the machine-readable record required by the issue."""
    checks = payload.get("qc", {}).get("checks", [])
    failures = [check for check in checks if check["status"] == "fail"]
    skips = [check for check in checks if check["status"] == "skip"]
    applied = bool(payload.get("effects")) and all(
        effect.get("applied") for effect in payload["effects"]
    )
    reason: str | None = None
    if not applied:
        skipped = [effect for effect in payload.get("effects", []) if not effect.get("applied")]
        reason = skipped[0].get("reason") if skipped else "effect_not_applied"
    elif failures:
        reason = failures[0]["name"]
    elif skips:
        reason = ",".join(check.get("reason") or "unknown" for check in skips)
    return {
        "effect": case.effect,
        "mode": case.mode,
        "status": "pass" if applied and not failures else "fail",
        "reason": reason,
        "metrics": {check["name"]: check.get("metrics", {}) for check in checks},
        "attempt": attempt,
    }


def _render_active(
    source: Path,
    tmp_path: Path,
    profile: Profile,
    case: SweepCase,
) -> dict[str, Any]:
    """Retry only a probabilistic no-op with a fixed, recorded attempt number."""
    payload: dict[str, Any] = {}
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        output = tmp_path / f"{case.effect}-{case.mode}-{attempt}.mp4"
        result = tmp_path / f"{case.effect}-{case.mode}-{attempt}.json"
        code = render(source, output, result, profile, attempt=attempt)
        payload = read_result(result)
        if code != 0:
            return payload
        if all(effect.get("applied") for effect in payload.get("effects", [])):
            payload["_sweep_attempt"] = attempt
            return payload
    payload["_sweep_attempt"] = _MAX_ATTEMPTS
    return payload


def _attempt(payload: dict[str, Any]) -> int:
    """Return the attempt stored by the active-render helper."""
    return int(payload.get("_sweep_attempt", 0))


def _disallowed_skips(record: dict[str, Any]) -> list[str]:
    """Return skip reasons that are not an allowed technical limitation."""
    reason = record.get("reason") or ""
    return [item for item in reason.split(",") if item and item not in _ALLOWED_SKIPS]
