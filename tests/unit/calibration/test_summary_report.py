"""Unit tests for the committed v0.1.0 calibration summary report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
REPORT_DIR = ROOT / "calibration" / "reports" / "v0.1.0"
SUMMARY_JSON = REPORT_DIR / "summary.json"
SUMMARY_MD = REPORT_DIR / "summary.md"
MANIFEST = ROOT / "calibration" / "corpus" / "manifest.json"
_MODULES = {"color", "grain", "microgeometry", "audio", "encoding"}
_REQUIRED_FAMILY_KEYS = {"id", "status", "budget", "evidence", "effects"}
_REQUIRED_PROFILE_KEYS = {
    "profile_id",
    "family_id",
    "recipe_version",
    "effects",
    "status",
}


def _summary() -> dict[str, Any]:
    return json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))


def test_summary_report_is_valid_json_with_required_sections() -> None:
    """The summary has a stable schema with modules, families, profiles and corpus."""
    summary = _summary()
    assert summary["version"] == "v0.1.0"
    for key in ("version", "families", "modules", "profiles", "corpus", "results"):
        assert key in summary
    assert isinstance(summary["families"], list)
    assert isinstance(summary["profiles"], list)
    assert isinstance(summary["corpus"], list)
    assert isinstance(summary["modules"], dict)
    assert isinstance(summary["results"], dict)
    assert set(summary["modules"]) == _MODULES


def test_summary_modules_document_selected_rejected_and_boundaries() -> None:
    """Every module records selected ranges, rejected values and failure boundaries."""
    modules = _summary()["modules"]
    for name in sorted(_MODULES):
        entry = modules[name]
        assert entry["selected"], name
        assert entry["rejected"], name
        assert entry["boundaries"], name
        for selected in entry["selected"]:
            assert selected["effect"]
            assert selected["range"]
            assert selected["reason"]
        for rejected in entry["rejected"]:
            assert rejected["effect"]
            assert rejected["reason"]
            assert "value" in rejected or "range" in rejected
        for boundary in entry["boundaries"]:
            assert boundary["effect"]
            assert boundary["reason"]
        assert entry["sweep"]["command"]
        assert entry["sweep"]["report"]


def test_summary_families_profiles_corpus_and_results_are_consistent() -> None:
    """Families, ten profiles, twelve corpus entries and voice/music results agree."""
    summary = _summary()
    families = summary["families"]
    assert len(families) >= 7
    for family in families:
        assert set(family) >= _REQUIRED_FAMILY_KEYS
        assert family["status"] == "candidate"
        assert family["budget"] >= 0.0
        assert family["evidence"].startswith("calibration/reports/v0.1.0/")
        assert (ROOT / family["evidence"]).is_file()
        assert family["effects"]

    profiles = summary["profiles"]
    assert len(profiles) == 10
    ids = {entry["profile_id"] for entry in profiles}
    assert len(ids) == 10
    family_ids = {family["id"] for family in families}
    covered = set()
    for entry in profiles:
        assert set(entry) >= _REQUIRED_PROFILE_KEYS
        assert entry["family_id"] in family_ids
        assert entry["status"] == "passed"
        assert entry["effects"]
        assert entry["metrics"]["voice"]
        assert entry["metrics"]["music"]
        assert entry["deterministic_repeat"]["matched"] is True
        covered.add(entry["family_id"])
    assert covered == family_ids

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    corpus = summary["corpus"]
    assert len(corpus) == 12
    assert [entry["id"] for entry in corpus] == sorted(entry["id"] for entry in manifest["entries"])
    categories = {entry["category"] for entry in corpus}
    assert categories == {"voice", "music"}
    assert sum(1 for entry in corpus if entry["category"] == "voice") == 5
    assert sum(1 for entry in corpus if entry["category"] == "music") == 7

    results = summary["results"]
    assert set(results) >= {"voice", "music"}
    for category in ("voice", "music"):
        metrics = results[category]["metrics"]
        assert metrics["ssim"]["min"] <= 1.0
        assert metrics["psnr"]["min"] > 0
        assert metrics["face_crop_psnr_mean"]["min"] >= 18.0
        assert metrics["profiles"]["runs"] == 10 * (5 if category == "voice" else 7)
        assert metrics["profiles"]["failures"] == 0

    rejected_effects = {entry["effect"] for entry in summary["rejected_effects"]}
    assert {"camera_jitter", "rotation_wobble"} <= rejected_effects
    assert summary["external"]["runs"].endswith("runs/v0.1.0")
    assert summary["external"]["approval"].endswith("approval/v0.1.0")


def test_summary_markdown_is_readable_and_contains_no_absolute_home_paths() -> None:
    """Summary text stays numeric/text-only and avoids personal absolute paths."""
    text = SUMMARY_MD.read_text(encoding="utf-8")
    assert "# Calibration" in text
    assert "voice" in text and "music" in text
    for module in _MODULES:
        assert module in text
    assert "/home/openchamber" not in text
    raw = SUMMARY_JSON.read_text(encoding="utf-8")
    assert "/home/openchamber" not in raw
    assert ".mp4" not in raw
    assert "base64" not in raw.lower()


def test_summary_combined_report_paths_and_rerun_commands_match_external_runs() -> None:
    """Combined report links and narrowed rerun instructions point at real paths."""
    summary = _summary()
    assert summary["external"]["combined_reports"] == [
        "runs/v0.1.0/final/combined/report.json",
        "runs/v0.1.0/final/combined-micro/report.json",
    ]
    commands = {entry["name"]: entry["command"] for entry in summary["rerun_commands"]}
    narrowed = commands["sweep-combined-micro"]
    assert "runs/v0.1.0/selected-inputs/combined-micro.json" in narrowed
    assert "runs/v0.1.0/rerun-combined-micro" in narrowed


def test_summary_encoding_reason_matches_measured_vmaf_minimum() -> None:
    """The encoding rationale quotes the actual worst VMAF from validation."""
    encoding = _summary()["modules"]["encoding"]
    measured = encoding["validation"]["categories"]["music"]["metrics"]["vmaf"]["min"]
    reason = encoding["selected"][0]["reason"]
    assert f"VMAF at least {measured:.2f}" in reason
    assert "88.29" not in reason
