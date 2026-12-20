"""Live smoke test: render ten calibrated candidate profiles on the real corpus."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import (
    PROFILE_REGISTRY,
    generate_profile,
    register_profile,
    resolve_profile,
)
from video_uniq_engine.render.service import run_render_request
from video_uniq_engine.schemas.job.models import RenderRequest

pytestmark = [pytest.mark.live, pytest.mark.integration]

_ROOT = Path(__file__).resolve().parents[3]
_SUMMARY = _ROOT / "calibration" / "reports" / "v0.1.0" / "summary.json"
_MANIFEST = _ROOT / "calibration" / "corpus" / "manifest.json"
_CORPUS_ENV = "VIDEO_UNIQ_ENGINE_CORPUS_DIR"
_DEFAULT_CORPUS = Path("/home/openchamber/Videos/uniq-calibration")


def _profile_ids() -> list[str]:
    summary = json.loads(_SUMMARY.read_text(encoding="utf-8"))
    return [entry["profile_id"] for entry in summary["profiles"]]


def _grain_profile_id() -> str:
    summary = json.loads(_SUMMARY.read_text(encoding="utf-8"))
    for entry in summary["profiles"]:
        if any(effect["name"] == "noise_grain" for effect in entry["effects"]):
            return entry["profile_id"]
    raise AssertionError("summary profiles have no noise_grain profile")


def _corpus_root() -> Path:
    return Path(os.environ.get(_CORPUS_ENV, _DEFAULT_CORPUS))


def _representative_entries() -> list[dict[str, Any]]:
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    selected: list[dict[str, Any]] = []
    for category in ("voice", "music"):
        for entry in manifest["entries"]:
            if entry["category"] != category:
                continue
            if (_corpus_root() / entry["path"]).is_file():
                selected.append(entry)
                break
    return selected


@pytest.fixture(scope="module")
def live_entries() -> list[dict[str, Any]]:
    entries = _representative_entries()
    if len(entries) < 2:
        pytest.skip(f"live calibration corpus is absent under {_corpus_root()}")
    return entries


def _render(profile_id: str, source: Path, output: Path, result: Path) -> dict[str, Any]:
    request = RenderRequest(
        schema_version=2,
        input=source,
        output=output,
        profile=profile_id,
        copy_index=0,
        attempt=0,
        result=result,
    )
    code = run_render_request(request)
    payload = json.loads(result.read_text(encoding="utf-8"))
    assert code == 0, payload.get("error")
    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert output.is_file()
    return payload


@pytest.mark.parametrize("profile_id", _profile_ids())
def test_calibrated_profile_generates_and_renders_on_live_corpus(
    profile_id: str,
    live_entries: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Each candidate profile is generated deterministically and passes the guard."""
    profile = generate_profile(profile_id, allow_candidates=True)
    assert profile.id == profile_id
    with pytest.raises(EngineError) as production:
        resolve_profile(profile_id)
    assert production.value.code == "profile_not_calibrated"
    register_profile(profile)
    try:
        for entry in live_entries:
            source = _corpus_root() / entry["path"]
            output = tmp_path / f"{entry['category']}.mp4"
            result = tmp_path / f"{entry['category']}.json"
            payload = _render(profile_id, source, output, result)
            checks = {check["name"]: check for check in payload["qc"]["checks"]}
            assert payload["profile"] == profile_id
            assert payload["recipe_version"] == profile.recipe_version
            assert checks["ssim"]["status"] == "pass"
            assert checks["psnr"]["status"] == "pass"
            assert checks["audio_level"]["status"] == "pass"
            assert checks["face_preservation"]["status"] == "pass"
            assert checks["vmaf"]["status"] in {"pass", "skip"}
            if checks["vmaf"]["status"] == "skip":
                assert checks["vmaf"]["reason"] in {
                    "vmaf_unavailable",
                    "vmaf_model_unavailable",
                    "vmaf_not_applicable",
                }
    finally:
        PROFILE_REGISTRY.pop(profile_id, None)


def test_calibrated_profile_repeat_is_deterministic_on_live_corpus(
    live_entries: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    """A grain profile repeat keeps seed, plan, digest and metrics."""
    profile_id = _grain_profile_id()
    entry = next(item for item in live_entries if item["category"] == "voice")
    source = _corpus_root() / entry["path"]
    profile = generate_profile(profile_id, allow_candidates=True)
    register_profile(profile)
    try:
        first = _render(profile_id, source, tmp_path / "first.mp4", tmp_path / "first.json")
        second = _render(profile_id, source, tmp_path / "second.mp4", tmp_path / "second.json")
    finally:
        PROFILE_REGISTRY.pop(profile_id, None)
    assert first["seed"] == second["seed"]
    assert first["recipe_version"] == second["recipe_version"]
    assert first["effects"] == second["effects"]
    assert first["filter_complex"] == second["filter_complex"]
    assert first["output_sha256"] == second["output_sha256"]
    first_checks = {check["name"]: check.get("metrics") for check in first["qc"]["checks"]}
    second_checks = {check["name"]: check.get("metrics") for check in second["qc"]["checks"]}
    assert first_checks == second_checks
