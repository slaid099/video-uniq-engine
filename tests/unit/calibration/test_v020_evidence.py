"""Unit tests for the committed v0.2.0 candidate sweep evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases

ROOT = Path(__file__).resolve().parents[3]
REPORT_DIR = ROOT / "calibration" / "reports" / "v0.2.0"
EVIDENCE_JSON = REPORT_DIR / "evidence.json"
EVIDENCE_MD = REPORT_DIR / "evidence.md"
CANDIDATES = ROOT / "calibration" / "cases" / "v0.2.0" / "candidates.json"
OVERLAY = ROOT / "calibration" / "cases" / "v0.2.0" / "overlay.json"
CASES = (CANDIDATES, OVERLAY)


def _evidence() -> dict[str, Any]:
    return json.loads(EVIDENCE_JSON.read_text(encoding="utf-8"))


def _declared_ranges(evidence: dict[str, Any]) -> dict[str, set[str]]:
    ranges: dict[str, set[str]] = {}
    for family in evidence["families"]:
        for effect in family["effects"]:
            for name in effect["params"]:
                if name.endswith(("_min", "_max")):
                    ranges.setdefault(name, set()).add(family["id"])
    return ranges


def test_evidence_has_version_split_and_valid_cases() -> None:
    """Evidence identifies v0.2.0 tune sweep and case files parse via load_cases."""
    evidence = _evidence()
    assert evidence["version"] == "v0.2.0"
    assert evidence["split"] == "tune"
    assert evidence["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert evidence["cases"] == [
        "calibration/cases/v0.2.0/candidates.json",
        "calibration/cases/v0.2.0/overlay.json",
    ]
    case_ids: set[str] = set()
    for path in CASES:
        cases = load_cases(path)
        assert cases
        case_ids.update(case.id for case in cases)
    assert case_ids
    baseline = evidence["baseline"]
    assert baseline["copies"] == 1
    assert baseline["comparisons"] + baseline["render_errors"] == 80
    assert baseline["failure_codes"]
    assert baseline["unverified"] == 0
    assert baseline["judge_errors"] == 0
    assert baseline["profiles"] == 10
    evidence_md = EVIDENCE_MD.read_text(encoding="utf-8")
    if baseline["render_errors"] == 1:
        assert baseline["ok"] is False
        assert "calib/microgeometry-2" in evidence_md
        assert "voice/53_02_06" in evidence_md
        assert "qc_failed" in evidence_md
        assert "face_preservation" in evidence_md
        assert "crop_ssim_mean=0.66646" in evidence_md
        assert "1204901117873849762" in evidence_md
    else:
        assert baseline["render_errors"] == 0
        assert baseline["comparisons"] == 80
        assert baseline["ok"] is True


def test_candidate_families_are_complete_and_evidence_path_exists() -> None:
    """Candidate families have effects, non-negative budget and existing evidence."""
    evidence = _evidence()
    assert evidence["families"]
    for family in evidence["families"]:
        assert family["id"].startswith("family/")
        assert family["status"] == "candidate"
        assert family["budget"] >= 0.0
        assert family["evidence"] == "calibration/reports/v0.2.0/evidence.json"
        assert (ROOT / family["evidence"]).is_file()
        assert family["description"]
        assert family["effects"]
        for effect in family["effects"]:
            assert effect["name"]
            assert isinstance(effect["params"], dict)


def test_range_validation_covers_all_declared_ranges() -> None:
    """Every declared *_min/*_max parameter appears in range_validation."""
    evidence = _evidence()
    declared = _declared_ranges(evidence)
    assert declared
    validated = evidence["range_validation"]
    for family in evidence["families"]:
        family_id = family["id"]
        assert family_id in validated, family_id
        entry = validated[family_id]
        assert entry["cases"], family_id
        bounds: dict[str, Any] = {}
        for effect in family["effects"]:
            bounds.update(effect["params"])
        for param in bounds:
            if param.endswith(("_min", "_max")):
                assert param in entry["bounds"], (family_id, param)
        for case in entry["cases"].values():
            assert case["runs"] == case["successes"] + case["failures"]
    for param, family_ids in declared.items():
        for family_id in family_ids:
            assert param in validated[family_id]["bounds"]


def test_runs_successes_and_failures_are_consistent() -> None:
    """Case runs split exactly into successes and failures with reasons."""
    evidence = _evidence()
    case_entries = evidence["results"]["cases"]
    assert case_entries
    for entry in case_entries.values():
        assert entry["runs"] == entry["successes"] + entry["failures"]
        if entry["failures"]:
            assert entry["failure_reasons"]
            assert entry["qc_failures"]
    for entry in evidence["combinations"]:
        assert entry["runs"] == entry["successes"] + entry["failures"]
        assert entry["family_id"].startswith("family/")
        assert entry["case_id"]
        assert entry["metrics"] == case_entries[entry["case_id"]]["metrics"]
    for entry in evidence["rejected_effects"]:
        assert entry["effect"]
        assert entry["reason"]


def test_vmaf_skips_are_disclosed_and_excluded_from_stats() -> None:
    """VMAF QC skips are counted per category/case and excluded from stats."""
    evidence = _evidence()
    results = evidence["results"]
    voice = results["voice"]
    music = results["music"]
    assert voice["vmaf_skipped"] == 8
    assert voice["vmaf_skip_reasons"] == {
        "vmaf_not_applicable": 6,
        "time_map_required": 2,
    }
    assert music["vmaf_skipped"] == 17
    assert music["vmaf_skip_reasons"] == {
        "vmaf_not_applicable": 10,
        "time_map_required": 7,
    }
    assert voice["metrics"]["vmaf"]["count"] == 22
    assert music["metrics"]["vmaf"]["count"] == 32
    cases = results["cases"]
    expected = {
        "candidate-frame-repeat": (1, {"time_map_required": 1}),
        "candidate-speed": (4, {"time_map_required": 4}),
        "candidate-speed-frame-repeat": (4, {"time_map_required": 4}),
        "candidate-overlay-min": (8, {"vmaf_not_applicable": 8}),
        "candidate-overlay-max": (8, {"vmaf_not_applicable": 8}),
    }
    for case_id, (skipped, reasons) in expected.items():
        assert cases[case_id]["vmaf_skipped"] == skipped
        assert cases[case_id]["vmaf_skip_reasons"] == reasons
    for entry in cases.values():
        assert entry["vmaf_skipped"] == sum(entry["vmaf_skip_reasons"].values())
        assert entry["metrics"]["vmaf"]["count"] == entry["successes"] - entry["vmaf_skipped"]
    md = EVIDENCE_MD.read_text(encoding="utf-8")
    assert "vmaf_not_applicable" in md
    assert "time_map_required" in md
    assert "vmaf_skipped=0" not in md


def test_skipped_qc_checks_are_disclosed_and_rejected_cases_not_hidden() -> None:
    """Skipped QC checks are explicit; frame-repeat without face QC is rejected."""
    evidence = _evidence()
    cases = evidence["results"]["cases"]
    frame_repeat = cases["candidate-frame-repeat"]
    skips = frame_repeat["qc_skips"]
    assert skips
    voice_skip = next(s for s in skips if s["video_id"] == "voice/53_02_06")
    skipped_names = {c["name"] for c in voice_skip["checks"]}
    assert {"ssim", "psnr", "vmaf", "face_preservation"} <= skipped_names
    assert all(c["reason"] == "time_map_required" for c in voice_skip["checks"])
    family_ids = {family["id"] for family in evidence["families"]}
    assert "family/frame-repeat" not in family_ids
    rejected = {entry["effect"]: entry["reason"] for entry in evidence["rejected_effects"]}
    assert "frame_repeat" in rejected
    assert "voice/53_02_06" in rejected["frame_repeat"]
    assert "time_map_required" in rejected["frame_repeat"]
    assert "face_preservation" in rejected["frame_repeat"]
    for family in evidence["families"]:
        slug = family["id"].removeprefix("family/")
        case_id = f"candidate-{slug}"
        for skip in cases[case_id]["qc_skips"]:
            for check in skip["checks"]:
                assert check["name"] == "vmaf"
                assert check["reason"] == "vmaf_not_applicable"
    md = EVIDENCE_MD.read_text(encoding="utf-8")
    assert "candidate-frame-repeat" in md
    assert "time_map_required" in md
    assert "face preservation was not verified" in md


def test_widened_segment_speed_range_is_pinned_and_recorded() -> None:
    """candidate-segment-speed pins widened 0.90-1.10 factors and is in evidence."""
    raw = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    raw_case = next(case for case in raw["cases"] if case["id"] == "candidate-segment-speed")
    assert raw_case["attempts"] == [0]
    params = raw_case["effects"][0]["params"]
    assert raw_case["effects"][0]["name"] == "segment_speed"
    assert params == {
        "intensity_min": 0.04,
        "intensity_max": 0.08,
        "factor_min": 0.90,
        "factor_max": 1.10,
        "distribution": "uniform",
    }
    cases = {case.id: case for case in load_cases(CANDIDATES)}
    loaded = cases["candidate-segment-speed"]
    assert loaded.effects[0].name == "segment_speed"
    assert loaded.effects[0].params["factor_min"] == 0.90
    assert loaded.effects[0].params["factor_max"] == 1.10

    evidence = _evidence()
    result = evidence["results"]["cases"]["candidate-segment-speed"]
    assert result["runs"] == result["successes"] + result["failures"]
    assert result["runs"] == 8
    assert result["failures"] == 1
    assert result["failure_reasons"]
    assert result["qc_failures"]
    assert any(
        "music/022" in reason and "face_preservation" in reason
        for reason in result["failure_reasons"]
    )
    assert result["vmaf_skipped"] == sum(result["vmaf_skip_reasons"].values())
    assert result["metrics"]["vmaf"]["count"] == result["successes"] - result["vmaf_skipped"]
    assert result["metrics"]["ssim"]["worst"] == 0.866514
    assert result["metrics"]["psnr"]["worst"] == 24.614155
    assert result["metrics"]["vmaf"]["worst"] == 58.739922

    category = evidence["results"]["cases_by_category"]["candidate-segment-speed"]
    assert category["voice"]["runs"] == 3
    assert category["music"] == {"runs": 5, "successes": 4, "failures": 1}

    rejected = next(
        entry
        for entry in evidence["rejected_effects"]
        if entry["effect"] == "segment_speed" and entry["case_id"] == "candidate-segment-speed"
    )
    assert rejected["effects"] == ["segment_speed"]
    assert "factor" in rejected["reason"] or "0.90" in rejected["reason"]
    assert "music/022" in rejected["reason"]
    assert "face_preservation" in rejected["reason"]

    widened = evidence["range_validation"]["candidate-segment-speed"]
    assert widened["bounds"] == {"factor_min": 0.90, "factor_max": 1.10}
    assert widened["cases"]["candidate-segment-speed"] == {
        "runs": 8,
        "successes": 7,
        "failures": 1,
    }
    assert "candidate-segment-speed" in EVIDENCE_MD.read_text(encoding="utf-8")
    assert "0.90-1.10" in EVIDENCE_MD.read_text(encoding="utf-8")


def test_evidence_contains_no_absolute_paths_or_media_markers() -> None:
    """Committed evidence stays compact and carries no host paths or media."""
    for path in (EVIDENCE_JSON, EVIDENCE_MD):
        text = path.read_text(encoding="utf-8")
        for marker in ("/home/", ".mp4", "base64", "/tmp/"):
            assert marker not in text, (path.name, marker)
    assert EVIDENCE_JSON.stat().st_size < 200_000
    assert EVIDENCE_MD.stat().st_size < 100_000
