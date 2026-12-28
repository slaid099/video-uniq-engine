"""Committed v0.4.0 audio-video combo case and report invariants."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.4.0"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.4.0"
_ALLOWED_CODES = {"video_fingerprint_match", "audio_fingerprint_match"}
_TUNE_VIDEOS = (
    "voice/53_02_04",
    "voice/53_02_05",
    "voice/53_02_06",
    "music/009",
    "music/010",
    "music/011",
    "music/022",
    "music/023",
)
_COMBO_IDS = (
    "combo-v040-audio-solo",
    "combo-v040-audio-rotate-wobble",
    "combo-v040-audio-self-blur",
    "combo-v040-audio-all-video",
)
_VIDEO_CASES = {
    "combo-v040-audio-rotate-wobble": {"rotate", "rotation_wobble"},
    "combo-v040-audio-self-blur": {"pip_composite"},
    "combo-v040-audio-all-video": {"rotate", "rotation_wobble", "pip_composite"},
}
_HISTORICAL = {
    "self_blur_alone_probe": {
        "videos": 3,
        "video_fingerprint_match": 3,
        "audio_fingerprint_match": 3,
        "both_broken": 0,
    },
    "v0_3_0_heldout": {"comparisons": 456, "both_broken": 0},
    "v0_3_0_audio_replace_solo": {
        "comparisons": 8,
        "video_fingerprint_match": 8,
        "audio_fingerprint_match": 3,
        "both_broken": 0,
    },
}
_FORBIDDEN_TOKENS = (
    "ssim",
    "psnr",
    "vmaf",
    "face_preservation",
    "face_crop",
    "vmaf_skipped",
    "vmaf_skip_reasons",
    "qc_skips",
    "score",
    "threshold",
    "similarity",
    "/home/",
    ".mp4",
    "base64",
    "/tmp/",
    "contact_sheets",
)


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_document() -> dict[str, Any]:
    return _load(_CASES / "combo.json")


def _report() -> dict[str, Any]:
    return _load(_REPORTS / "combo.json")


def _by_id() -> dict[str, dict[str, Any]]:
    return {case["id"]: case for case in _case_document()["cases"]}


def _effect_names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def _params(case: dict[str, Any], name: str) -> dict[str, Any]:
    for effect in case["effects"]:
        if effect["name"] == name:
            return effect["params"]
    raise AssertionError(f"{case['id']} has no {name} effect")


def test_combo_cases_load_with_audio_first_and_no_duplicates() -> None:
    """Four tune cases carry a single first audio pre-pass and unique effects."""
    document = _case_document()
    assert "params" not in document

    cases = load_cases(_CASES / "combo.json")
    ids = [case.id for case in cases]
    assert ids == list(_COMBO_IDS)
    assert len(ids) == len(set(ids)) == 4
    assert all(case.attempts == (0,) for case in cases)

    by_id = _by_id()
    for case_id, case in by_id.items():
        names = _effect_names(case)
        assert len(names) == len(set(names)), f"{case_id} duplicates an effect"
        assert names.count("audio_replace") == 1
        assert names.index("audio_replace") == 0
        assert names[0] == "audio_replace"
        assert set(names) - {"audio_replace"} == _VIDEO_CASES.get(case_id, set())


def test_audio_candidate_is_strong_replacement_from_probe() -> None:
    """The audio candidate is the probe's strong deterministic replacement."""
    by_id = _by_id()
    for case_id in _COMBO_IDS:
        params = _params(by_id[case_id], "audio_replace")
        assert params["audio_replace_enabled"] is True
        assert params["audio_replace_dir"] == "audio"
        assert params["audio_replace_required"] is True
        assert params["audio_replace_probability_min"] == 1.0
        assert params["audio_replace_probability_max"] == 1.0
        assert params["audio_replace_channel_skip_min"] == 0.0
        assert params["audio_replace_channel_skip_max"] == 0.0
        assert params["audio_replace_strength_min"] == 1.0
        assert params["audio_replace_strength_max"] == 1.0

    text = (_CASES / "combo.json").read_text(encoding="utf-8")
    assert "/" not in text
    assert ".mp4" not in text
    assert "base64" not in text


def test_video_effects_stay_inside_approved_v030_bounds() -> None:
    """Rotate, wobble and self-blur stay within approved maxima without assets."""
    by_id = _by_id()
    for case_id, names in _VIDEO_CASES.items():
        case = by_id[case_id]
        if "rotate" in names:
            params = _params(case, "rotate")
            assert params["rotate_max"] <= 4.0
            assert params["rotate_min"] >= -4.0
        if "rotation_wobble" in names:
            params = _params(case, "rotation_wobble")
            assert params["rotation_wobble_depth_max"] <= 2.0
            assert params["rotation_wobble_depth_min"] >= 0.0
        if "pip_composite" in names:
            params = _params(case, "pip_composite")
            assert params["pip_composite_mode"] == "self_blur"
            assert params["pip_require_asset"] is False
            assert params["pip_self_blur_scale_min"] == 0.85
            assert params["pip_self_blur_scale_max"] == 0.85
            assert 1.10 <= params["pip_self_blur_zoom_min"] <= 1.30
            assert 1.10 <= params["pip_self_blur_zoom_max"] <= 1.30
            assert 30.0 <= params["pip_self_blur_blur_sigma_min"] <= 50.0
            assert 30.0 <= params["pip_self_blur_blur_sigma_max"] <= 50.0
            assert "pip_dir" not in params

    assert "overlay" not in json.dumps(_case_document())


def test_combo_report_matrix_and_totals_are_consistent() -> None:
    """The committed 4x8 matrix exposes pass/fail and both fingerprint checks."""
    report = _report()
    assert report["version"] == "v0.4.0"
    assert report["case_file"] == "calibration/cases/v0.4.0/combo.json"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["copies"] == 1
    assert report["judge_version"] == "2026-12-21.1"
    assert report["counts"] == {"cases": 4, "videos": 8, "comparisons": 32}
    assert report["candidate_source"]["case_id"] == "probe-audio-replace-strong"
    assert report["candidate_source"]["probe_report"] == "calibration/reports/v0.4.0/probe.json"

    cases = _by_id()
    report_by_id = {case["case_id"]: case for case in report["cases"]}
    assert set(report_by_id) == set(cases) == set(_COMBO_IDS)

    code_totals: Counter[str] = Counter()
    both_total = 0
    for case_id, case in cases.items():
        row = report_by_id[case_id]
        names = _effect_names(case)
        assert row["effects"] == names
        assert row["params"] == {effect["name"]: effect["params"] for effect in case["effects"]}
        assert row["kind"] == ("solo_audio" if len(names) == 1 else "combo")
        matrix = row["matrix"]
        assert [entry["video_id"] for entry in matrix] == list(_TUNE_VIDEOS)
        assert row["comparisons"] == len(_TUNE_VIDEOS)
        passed = sum(1 for entry in matrix if entry["status"] == "passed")
        failed = sum(1 for entry in matrix if entry["status"] == "failed")
        assert row["passed"] == passed
        assert row["failed"] == failed
        assert passed + failed == row["comparisons"]
        observed: Counter[str] = Counter()
        audio_broken = video_broken = both_broken = 0
        for entry in matrix:
            assert entry["category"] == entry["video_id"].split("/", 1)[0]
            assert entry["status"] in {"passed", "failed"}
            assert set(entry["failure_codes"]) <= _ALLOWED_CODES
            observed.update(entry["failure_codes"])
            audio = "audio_fingerprint_match" not in entry["failure_codes"]
            video = "video_fingerprint_match" not in entry["failure_codes"]
            audio_broken += audio
            video_broken += video
            both_broken += audio and video
        expected_codes = {code: observed.get(code, 0) for code in _ALLOWED_CODES}
        assert row["failure_codes"] == expected_codes
        assert row["video_fingerprint_count"] == expected_codes["video_fingerprint_match"]
        assert row["audio_fingerprint_count"] == expected_codes["audio_fingerprint_match"]
        assert row["audio_broken"] == audio_broken
        assert row["video_broken"] == video_broken
        assert row["both_broken"] == both_broken
        code_totals.update(expected_codes)
        both_total += both_broken

    assert report["totals"]["comparisons"] == sum(row["comparisons"] for row in report["cases"])
    assert report["totals"]["comparisons"] == 32
    assert report["totals"]["passed"] == sum(row["passed"] for row in report["cases"])
    assert report["totals"]["failed"] == sum(row["failed"] for row in report["cases"])
    assert report["totals"]["passed"] + report["totals"]["failed"] == 32
    assert report["totals"]["unverified"] == 0
    assert report["totals"]["judge_errors"] == 0
    assert report["totals"]["render_errors"] == 0
    assert report["totals"]["failure_codes"] == {
        code: code_totals.get(code, 0) for code in _ALLOWED_CODES
    }
    assert report["both_fingerprints"]["comparisons"] == 32
    assert report["both_fingerprints"]["both_broken"] == both_total
    assert report["both_fingerprints"]["both_broken_cases"] == {
        row["case_id"]: row["both_broken"] for row in report["cases"]
    }


def test_solo_audio_control_is_reported_separately() -> None:
    """The solo audio control keeps its own counts and may keep video matched."""
    report = _report()
    solo = {row["case_id"]: row for row in report["cases"]}["combo-v040-audio-solo"]
    control = report["solo_audio_control"]
    assert control == {
        "case_id": "combo-v040-audio-solo",
        "comparisons": solo["comparisons"],
        "passed": solo["passed"],
        "failed": solo["failed"],
        "audio_broken": solo["audio_broken"],
        "video_broken": solo["video_broken"],
        "both_broken": solo["both_broken"],
        "note": control["note"],
    }
    assert "video_fingerprint_match" in control["note"]
    assert control["video_broken"] <= control["comparisons"]


def test_historical_context_stays_separate_and_unrewritten() -> None:
    """Past facts are labelled and match the named historical measurements."""
    report = _report()
    historical = report["historical_context"]
    assert "not measured" in historical["note"].lower()
    for key, expected in _HISTORICAL.items():
        assert historical[key] == expected


def test_combo_report_has_no_quality_tokens_or_absolute_paths() -> None:
    """Committed artifacts stay compact and free of scores, media and paths."""
    json_path = _REPORTS / "combo.json"
    markdown_path = _REPORTS / "combo.md"
    assert json_path.stat().st_size < 200 * 1024
    assert markdown_path.stat().st_size < 100 * 1024
    for path in (json_path, markdown_path, _CASES / "combo.json"):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"


def test_v030_approvals_and_reports_stay_frozen() -> None:
    """The previous release's approvals and reports keep their verdicts."""
    approval = _load(_ROOT / "calibration" / "approvals" / "v0.3.0.json")
    text = json.dumps(approval)
    assert approval["version"] == "v0.3.0"
    assert 'rotate_max": 4.0' in text
    assert 'rotation_wobble_depth_max": 2.0' in text
    probe = _load(_REPORTS / "probe.json")
    assert probe["version"] == "v0.4.0"
    assert probe["counts"]["comparisons"] == 168
