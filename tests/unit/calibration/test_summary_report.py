"""Unit tests for the committed v0.1.0 calibration summary report."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
REPORT_DIR = ROOT / "calibration" / "reports" / "v0.1.0"
SUMMARY_JSON = REPORT_DIR / "summary.json"
SUMMARY_MD = REPORT_DIR / "summary.md"
MANIFEST = ROOT / "calibration" / "corpus" / "manifest-v0.1.0.json"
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
    assert len(families) == 8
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


def test_v010_manifest_snapshot_stays_compatible_with_summary() -> None:
    """The v0.1.0 manifest snapshot lists the 12 old entries and defaults to tune."""
    from video_uniq_engine.calibration.corpus import load_manifest

    manifest = load_manifest(MANIFEST)
    assert manifest.schema_version == 1
    assert len(manifest.entries) == 12
    assert {entry.category for entry in manifest.entries} == {"voice", "music"}
    assert {entry.split for entry in manifest.entries} == {"tune"}
    assert "split" not in MANIFEST.read_text(encoding="utf-8")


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


def test_summary_vmaf_excludes_skipped_checks_and_discloses_skips() -> None:
    """Skipped VMAF checks stay out of statistics and are counted per profile/category."""
    summary = _summary()
    profiles = {entry["profile_id"]: entry for entry in summary["profiles"]}
    skipped_profiles = ("calib/microgeometry-2", "calib/microgeometry-encoding-112")
    for profile_id in skipped_profiles:
        profile = profiles[profile_id]
        for category, expected_skips in (("voice", 5), ("music", 7)):
            category_entry = profile["metrics"][category]
            assert category_entry["vmaf_skipped"] == expected_skips
            assert category_entry["vmaf_skip_reasons"] == {"vmaf_not_applicable": expected_skips}
            metrics = category_entry["metrics"]
            assert metrics["vmaf_skipped"] == expected_skips
            assert metrics["vmaf_skip_reasons"] == {"vmaf_not_applicable": expected_skips}
            assert "vmaf" not in metrics
    for profile_id, profile in profiles.items():
        if profile_id in skipped_profiles:
            continue
        for category, expected_count in (("voice", 5), ("music", 7)):
            metrics = profile["metrics"][category]["metrics"]
            assert metrics["vmaf_skipped"] == 0
            assert metrics["vmaf_skip_reasons"] == {}
            assert metrics["vmaf"]["count"] == expected_count
            assert metrics["vmaf"]["min"] > 80.0
    for category, total_runs, expected_skips, expected_count in (
        ("voice", 50, 10, 40),
        ("music", 70, 14, 56),
    ):
        result = summary["results"][category]
        metrics = result["metrics"]
        assert result["runs"] == total_runs
        assert result["vmaf_skipped"] == expected_skips
        assert result["vmaf_skip_reasons"] == {"vmaf_not_applicable": expected_skips}
        assert metrics["vmaf_skipped"] == expected_skips
        assert metrics["vmaf_skip_reasons"] == {"vmaf_not_applicable": expected_skips}
        assert metrics["vmaf"]["count"] == expected_count
        assert metrics["vmaf"]["min"] > 80.0
    micro_module = summary["modules"]["microgeometry"]["validation"]["categories"]
    for category, expected_skips in (("voice", 10), ("music", 14)):
        metrics = micro_module[category]["metrics"]
        assert metrics["vmaf_skipped"] == expected_skips
        assert metrics["vmaf_skip_reasons"] == {"vmaf_not_applicable": expected_skips}
        assert "vmaf" not in metrics
    encoding_module = summary["modules"]["encoding"]["validation"]["categories"]
    for category, expected_count in (("voice", 10), ("music", 14)):
        metrics = encoding_module[category]["metrics"]
        assert metrics["vmaf_skipped"] == 0
        assert metrics["vmaf_skip_reasons"] == {}
        assert metrics["vmaf"]["count"] == expected_count
        assert metrics["vmaf"]["min"] > 80.0
    text = SUMMARY_MD.read_text(encoding="utf-8")
    assert "VMAF is not applicable" in text
    assert "excluded from every VMAF statistic" in text
    assert "24 skipped VMAF checks" in text
    for profile_id in skipped_profiles:
        assert profile_id in text
    assert "passing checks only" in text
    assert "vmaf_not_applicable" in text
    assert "skipped VMAF checks (`vmaf_not_applicable`) are excluded" in text


def test_summary_range_validation_covers_every_declared_family_bound() -> None:
    """Every declared family min/max is exercised by passing full-corpus cases."""
    summary = _summary()
    families = {entry["id"]: entry for entry in summary["families"]}
    range_validation = summary["range_validation"]
    assert set(range_validation) == set(families)
    for family_id, family in families.items():
        entry = range_validation[family_id]
        assert entry["cases"], family_id
        for case_id, stats in entry["cases"].items():
            assert stats["runs"] == 12, (family_id, case_id)
            assert stats["failures"] == 0, (family_id, case_id)
            assert stats["successes"] == 12, (family_id, case_id)
        for effect in family["effects"]:
            effect_bounds = entry["bounds"][effect["name"]]
            for key, value in effect["params"].items():
                if not key.endswith(("_min", "_max")):
                    continue
                tested = [float(item) for item in effect_bounds[key]["tested_values"]]
                assert any(math.isclose(float(value), item) for item in tested), (
                    family_id,
                    effect["name"],
                    key,
                    value,
                    tested,
                )
    text = SUMMARY_MD.read_text(encoding="utf-8")
    assert "## Range validation" in text


def test_summary_audio_selected_effects_have_rejected_boundary_evidence() -> None:
    """Each selected audio effect records a rejected value and boundary reason."""
    audio = _summary()["modules"]["audio"]
    selected = {entry["effect"] for entry in audio["selected"]}
    rejected = {entry["effect"] for entry in audio["rejected"]}
    boundaries = {entry["effect"] for entry in audio["boundaries"]}
    for name in selected:
        assert name in rejected, name
        assert name in boundaries, name
    poison_reason = next(
        entry["reason"] for entry in audio["selected"] if entry["effect"] == "audio_spectral_poison"
    )
    assert "17-19 kHz" in poison_reason
    assert "0.001-0.003" in poison_reason
    assert "0.2-0.4" in poison_reason
    assert "nyquist_exceeded" in poison_reason
    assert "applies only on music" in poison_reason
    assert "up to 19 kHz" not in poison_reason


def test_summary_encoding_reports_measured_bitrates_and_file_size() -> None:
    """Encoding validation records measured video/audio bitrates and output size."""
    encoding = _summary()["modules"]["encoding"]
    validation = encoding["validation"]
    for category, expected_count in (("voice", 10), ("music", 14)):
        aggregate = validation["categories"][category]
        assert aggregate["successes"] == expected_count
        assert aggregate["failures"] == 0
        metrics = aggregate["metrics"]
        for name in (
            "output_video_bitrate_kbps",
            "output_audio_bitrate_kbps",
            "output_size_bytes",
        ):
            stats = metrics[name]
            assert stats["count"] == expected_count
            assert stats["min"] > 0
            assert stats["min"] <= stats["mean"] <= stats["max"]
    per_case = validation["per_case"]
    assert set(per_case) == {"encoding-crf24-a128", "encoding-crf28-a96"}
    expected_audio = {"encoding-crf24-a128": 128, "encoding-crf28-a96": 96}
    for case_id, entry in per_case.items():
        assert entry["planned"]["audio_bitrate_kbps"] == expected_audio[case_id]
        for category, expected_count in (("voice", 5), ("music", 7)):
            case_category = entry["categories"][category]
            assert case_category["successes"] == expected_count
            assert case_category["failures"] == 0
            metrics = case_category["metrics"]
            for name in (
                "output_video_bitrate_kbps",
                "output_audio_bitrate_kbps",
                "output_size_bytes",
            ):
                assert metrics[name]["count"] == expected_count
                assert metrics[name]["min"] > 0
    reason = encoding["selected"][0]["reason"]
    assert "measured" in reason.lower()
    assert "kbps" in reason
    assert "bytes" in reason
    markdown = SUMMARY_MD.read_text(encoding="utf-8")
    assert "## Encoding measurements" in markdown
    assert "### Voice and music aggregates" in markdown
    assert "### Per-case values" in markdown
    assert "video kbps min/mean/max" in markdown
    assert "audio kbps min/mean/max" in markdown
    assert "size bytes min/mean/max" in markdown
    assert "encoding-crf24-a128" in markdown
    assert "encoding-crf28-a96" in markdown


def test_summary_hue_shift_is_narrowed_to_natural_range_with_rejected_green() -> None:
    """The color hue range is capped at 15 degrees and records the old green reject."""
    summary = _summary()
    color = summary["modules"]["color"]
    selected = next(entry for entry in color["selected"] if entry["effect"] == "hue_shift")
    declared_min = selected["range"]["hue_shift_min"]
    declared_max = selected["range"]["hue_shift_max"]
    assert declared_min == 5.0
    assert declared_max == 15.0
    assert declared_max <= 15.0
    family = next(entry for entry in summary["families"] if entry["id"] == "family/color")
    assert family["effects"][0]["params"]["hue_shift_min"] == 5.0
    assert family["effects"][0]["params"]["hue_shift_max"] == 15.0
    boundary = next(
        entry
        for entry in color["boundaries"]
        if entry["effect"] == "hue_shift" and entry.get("status") == "safe_family_max"
    )
    assert boundary["value"] == declared_max
    assert "12/12" in boundary["reason"]
    green = next(
        entry
        for entry in color["boundaries"]
        if entry["effect"] == "hue_shift" and entry.get("status") == "visual_quality_rejected_green"
    )
    assert green["value"] > declared_max
    assert "green" in green["reason"].lower()
    failed = [
        entry
        for entry in color["boundaries"]
        if entry["effect"] == "hue_shift"
        and ("failed" in entry.get("status", "") or "rejected" in entry.get("status", ""))
    ]
    assert failed, color["boundaries"]
    assert any(
        isinstance(entry.get("value"), (int, float)) and entry["value"] > declared_max
        for entry in failed
    )
    rejected = [
        entry
        for entry in color["rejected"]
        if entry["effect"] == "hue_shift"
        and (isinstance(entry.get("value"), (int, float)) or isinstance(entry.get("range"), list))
    ]
    assert rejected
    old_profile_reject = next(
        entry
        for entry in rejected
        if isinstance(entry.get("range"), list) and entry["range"][0] >= 60.0
    )
    assert "visual" in old_profile_reject["reason"].lower()
    assert "green" in old_profile_reject["reason"].lower()
    assert "5.0..120.0" in old_profile_reject["reason"]
    old_range_reject = next(entry for entry in rejected if entry.get("range") == [5.0, 120.0])
    assert old_range_reject["value"] == 120.0
    cases = summary["range_validation"]["family/color"]["cases"]
    max_case = f"color-hue-{int(declared_max):02d}"
    assert max_case in cases
    assert cases[max_case] == {"runs": 12, "successes": 12, "failures": 0}
    tested = summary["range_validation"]["family/color"]["bounds"]["hue_shift"]["hue_shift_max"][
        "tested_values"
    ]
    assert any(math.isclose(float(declared_max), float(value)) for value in tested)
    profiles = {entry["profile_id"]: entry for entry in summary["profiles"]}
    for profile_id in ("calib/color-12", "calib/color-14"):
        ranges = profiles[profile_id]["ranges"]
        hue = ranges[0]["range"]
        assert hue["hue_shift_min"] >= 5.0
        assert hue["hue_shift_max"] <= 15.0
    markdown = SUMMARY_MD.read_text(encoding="utf-8")
    assert selected["reason"] in markdown
    assert "visual-quality" in markdown.lower()
    assert "green" in markdown.lower()
    assert str(int(declared_max)) in markdown
