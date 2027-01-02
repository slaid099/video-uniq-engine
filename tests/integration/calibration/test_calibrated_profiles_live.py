"""Live smoke test: render every calibrated approved profile on the review clip."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine import __version__
from video_uniq_engine.effects.config import ASSET_ROOTS_ENV
from video_uniq_engine.render.profiles import (
    generate_profile,
    resolve_profile,
)
from video_uniq_engine.render.service import run_render_request
from video_uniq_engine.schemas.job.models import RenderRequest
from video_uniq_engine.utils.ffmpeg import ffprobe_binary, probe_media

pytestmark = [pytest.mark.live, pytest.mark.integration]

_ROOT = Path(__file__).resolve().parents[3]
_SUMMARY = _ROOT / "calibration" / "reports" / "v0.8.0" / "summary.json"
_MANIFEST = _ROOT / "calibration" / "corpus" / "manifest.json"
_CORPUS_ENV = "VIDEO_UNIQ_ENGINE_CORPUS_DIR"
_REFERENCE_CLIP = "voice/53_02_04"
_MAX_OUTPUT_BYTES = 50_000_000


_FORMAT_TAGS = {"compatible_brands", "major_brand", "minor_version"}
_STREAM_TAGS = {
    "video": {"encoder", "handler_name", "language", "vendor_id"},
    "audio": {"handler_name", "language", "vendor_id"},
}
_SOURCE_TAG_KEYS = {
    "comment",
    "creation_time",
    "device",
    "exif",
    "location",
    "title",
}


def _profile_ids() -> list[str]:
    summary = json.loads(_SUMMARY.read_text(encoding="utf-8"))
    assert summary["version"] == "v0.8.0"
    return [entry["profile_id"] for entry in summary["profiles"]]


def _probe_document(path: Path) -> dict[str, Any]:
    """Return the ffprobe document of one rendered file."""
    completed = subprocess.run(
        [
            ffprobe_binary(),
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-show_chapters",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


def _assert_clean_metadata(path: Path) -> None:
    """Assert no source tag, chapter or rotation side data survives."""
    document = _probe_document(path)
    format_tags = {
        str(key).lower(): str(value)
        for key, value in document.get("format", {}).get("tags", {}).items()
    }
    assert set(format_tags) <= _FORMAT_TAGS
    assert not {"encoder", "title", "comment"} & set(format_tags)
    assert document.get("chapters", []) == []
    for stream in document.get("streams", []):
        stream_tags = {
            str(key).lower(): str(value) for key, value in stream.get("tags", {}).items()
        }
        assert set(stream_tags) <= _STREAM_TAGS[stream["codec_type"]]
        assert not _SOURCE_TAG_KEYS & set(stream_tags)
        assert not any("Source" in value or "2020-01-01" in value for value in stream_tags.values())
        for side_data in stream.get("side_data_list", []):
            assert side_data.get("rotation", 0) in (0, None)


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


def _corpus_root() -> Path:
    raw = os.environ.get(_CORPUS_ENV)
    if not raw:
        pytest.skip(f"{_CORPUS_ENV} is not set")
    return Path(raw)


def _overlay_manifest(corpus: Path) -> Path | None:
    candidate = corpus / "assets" / "overlay-manifest.json"
    return candidate if candidate.is_file() else None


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


def _render(
    profile_id: str,
    source: Path,
    output: Path,
    result: Path,
    *,
    overlay_manifest: Path | None = None,
) -> dict[str, Any]:
    request = RenderRequest(
        schema_version=2,
        input=source,
        output=output,
        profile=profile_id,
        copy_index=0,
        attempt=0,
        result=result,
        overlay_manifest=overlay_manifest,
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
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each approved profile resolves and renders QC-clean on the review clip."""
    corpus = _corpus_root()
    entry = next(item for item in live_entries if item["id"] == _REFERENCE_CLIP)
    source = corpus / entry["path"]
    overlay_manifest = None
    if _has_overlay(profile_id):
        overlay_manifest = _overlay_manifest(corpus)
        if overlay_manifest is None:
            pytest.skip("overlay profiles need an external asset manifest")
        monkeypatch.setenv(ASSET_ROOTS_ENV, str(corpus / "assets"))
    profile = resolve_profile(profile_id)
    assert profile.id == profile_id
    assert generate_profile(profile_id) == profile
    output = tmp_path / f"{profile_id.replace('/', '-')}.mp4"
    result = tmp_path / f"{profile_id.replace('/', '-')}.json"
    payload = _render(
        profile_id,
        source,
        output,
        result,
        overlay_manifest=overlay_manifest,
    )
    checks = {check["name"]: check for check in payload["qc"]["checks"]}
    target = profile.target_geometry
    assert target is not None
    rendered = probe_media(output)
    assert payload["profile"] == profile_id
    assert payload["engine_version"] == __version__
    assert payload["recipe_version"] == profile.recipe_version
    assert (rendered.display_width, rendered.display_height) == (target.width, target.height)
    assert (rendered.width, rendered.height) == (target.width, target.height)
    assert checks["frame_size"]["status"] == "pass"
    assert checks["output_size"]["status"] == "pass"
    assert checks["audio_level"]["status"] == "pass"
    assert checks["black_frames"]["status"] == "pass"
    assert checks["crop"]["status"] == "pass"
    assert checks["flicker"]["status"] == "pass"
    assert checks["freeze"]["status"] == "pass"
    assert checks["uniform_frames"]["status"] == "pass"
    _assert_clean_metadata(output)
    limit = min(_MAX_OUTPUT_BYTES, 2 * source.stat().st_size)
    assert output.stat().st_size < limit
    if not _has_overlay(profile_id):
        assert all(effect.name != "overlay" for effect in profile.effects)


def test_calibrated_profile_repeat_is_deterministic_on_live_corpus(
    live_entries: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    """A grain profile repeat keeps seed, plan, digest and metrics."""
    profile_id = _grain_profile_id()
    entry = next(item for item in live_entries if item["id"] == _REFERENCE_CLIP)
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
