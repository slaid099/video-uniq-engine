"""Live smoke test: render ten calibrated approved profiles on the real corpus."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine import __version__
from video_uniq_engine.render.profiles import (
    generate_profile,
    resolve_profile,
)
from video_uniq_engine.render.service import run_render_request
from video_uniq_engine.schemas.job.models import RenderRequest

pytestmark = [pytest.mark.live, pytest.mark.integration]

_ROOT = Path(__file__).resolve().parents[3]
_SUMMARY = _ROOT / "calibration" / "reports" / "v0.5.0" / "summary.json"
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


def _has_overlay(profile_id: str) -> bool:
    summary = json.loads(_SUMMARY.read_text(encoding="utf-8"))
    entry = next(item for item in summary["profiles"] if item["profile_id"] == profile_id)
    return any(effect["name"] == "overlay" for effect in entry["effects"])


def _is_combined(profile_id: str) -> bool:
    summary = json.loads(_SUMMARY.read_text(encoding="utf-8"))
    entry = next(item for item in summary["profiles"] if item["profile_id"] == profile_id)
    return entry["kind"] == "combined"


def _corpus_root() -> Path:
    return Path(os.environ.get(_CORPUS_ENV, _DEFAULT_CORPUS))


def _corpus_entries() -> list[dict[str, Any]]:
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    return list(manifest["entries"])


@pytest.fixture(scope="module")
def live_entries() -> list[dict[str, Any]]:
    entries = _corpus_entries()
    missing = [entry["id"] for entry in entries if not (_corpus_root() / entry["path"]).is_file()]
    if missing:
        pytest.skip(f"live calibration corpus is absent under {_corpus_root()}: {missing}")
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
def test_calibrated_profile_resolves_and_renders_on_live_corpus(
    profile_id: str,
    live_entries: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Each approved profile resolves in production and passes the guard on all 12."""
    if _is_combined(profile_id):
        pytest.skip("combined profiles are summary evidence, not production ids")
    if _has_overlay(profile_id):
        pytest.skip("overlay profiles need an external asset manifest")
    profile = resolve_profile(profile_id)
    assert profile.id == profile_id
    assert generate_profile(profile_id) == profile
    for entry in live_entries:
        source = _corpus_root() / entry["path"]
        output = tmp_path / f"{entry['category']}-{entry['id'].replace('/', '-')}.mp4"
        result = tmp_path / f"{entry['category']}-{entry['id'].replace('/', '-')}.json"
        payload = _render(profile_id, source, output, result)
        checks = {check["name"]: check for check in payload["qc"]["checks"]}
        assert payload["profile"] == profile_id
        assert payload["engine_version"] == __version__
        assert payload["recipe_version"] == profile.recipe_version
        assert checks["audio_level"]["status"] == "pass"
        assert checks["black_frames"]["status"] == "pass"
        assert checks["crop"]["status"] == "pass"
        assert checks["flicker"]["status"] == "pass"
        assert checks["freeze"]["status"] == "pass"
        assert checks["uniform_frames"]["status"] == "pass"


def test_calibrated_profile_repeat_is_deterministic_on_live_corpus(
    live_entries: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    """A grain profile repeat keeps seed, plan, digest and metrics."""
    profile_id = _grain_profile_id()
    entry = next(item for item in live_entries if item["category"] == "voice")
    source = _corpus_root() / entry["path"]
    profile = resolve_profile(profile_id)
    first = _render(profile_id, source, tmp_path / "first.mp4", tmp_path / "first.json")
    second = _render(profile_id, source, tmp_path / "second.mp4", tmp_path / "second.json")
    assert profile.id == profile_id
    assert first["seed"] == second["seed"]
    assert first["recipe_version"] == second["recipe_version"]
    assert first["effects"] == second["effects"]
    assert first["filter_complex"] == second["filter_complex"]
    assert first["output_sha256"] == second["output_sha256"]
    first_checks = {check["name"]: check.get("metrics") for check in first["qc"]["checks"]}
    second_checks = {check["name"]: check.get("metrics") for check in second["qc"]["checks"]}
    assert first_checks == second_checks
