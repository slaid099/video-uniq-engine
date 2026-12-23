"""Unit tests for the committed v0.2.0 integrity-only evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases

ROOT = Path(__file__).resolve().parents[3]
CASES_DIR = ROOT / "calibration" / "cases" / "v0.2.0"
REPORT_DIR = ROOT / "calibration" / "reports" / "v0.2.0"
EVIDENCE_JSON = REPORT_DIR / "evidence.json"
EVIDENCE_MD = REPORT_DIR / "evidence.md"
CASE_FILES = (
    "candidates.json",
    "overlay.json",
    "ladders.json",
    "overlay-ladders.json",
    "control.json",
)
SLOTS = {
    "color": {"contrast", "gamma"},
    "grain": {"noise_grain"},
    "microgeometry": {"crop_zoom"},
    "overlay": {"overlay"},
    "audio": {"audio_midrange", "audio_echo", "audio_rate"},
    "segment_speed": {"segment_speed"},
    "speed": {"speed"},
    "frame_repeat": {"frame_repeat"},
    "encoding": {"encoding"},
}
CONTROL_EFFECTS = set().union(*SLOTS.values()) - {"audio_rate"}
LADDER_ENDPOINTS = {
    "ladder-segment-speed": ("factor_min", "factor_max", 0.9, 1.1),
    "ladder-speed": ("speed_min", "speed_max", 0.95, 1.05),
    "ladder-frame-repeat": (
        "frame_repeat_probability_min",
        "frame_repeat_probability_max",
        0.1,
        0.25,
    ),
    "ladder-color-grade": ("contrast_min", "contrast_max", 0.94, 1.06),
    "ladder-audio-rate": ("audio_rate_min", "audio_rate_max", 0.97, 1.03),
    "ladder-overlay": ("overlay_probability_min", "overlay_probability_max", 0.5, 1.0),
}


def _evidence() -> dict[str, Any]:
    return json.loads(EVIDENCE_JSON.read_text(encoding="utf-8"))


def _cases() -> dict[str, dict[str, Any]]:
    cases: dict[str, dict[str, Any]] = {}
    for name in CASE_FILES:
        loaded = load_cases(CASES_DIR / name)
        assert loaded, name
        for case in loaded:
            assert case.id not in cases, case.id
            cases[case.id] = {"source": name, "effects": case.effects, "attempts": case.attempts}
    return cases


def _walk(value: Any) -> list[Any]:
    seen = [value]
    if isinstance(value, dict):
        for item in value.values():
            seen.extend(_walk(item))
    elif isinstance(value, list):
        for item in value:
            seen.extend(_walk(item))
    return seen


def _effects(entry: dict[str, Any]) -> list[dict[str, Any]]:
    effects = entry.get("effects", [])
    assert isinstance(effects, list)
    return effects


def test_case_files_parse_uniquely_and_cover_the_declared_scope() -> None:
    """All five case files parse and hold unique attempts[0] cases with valid params."""
    cases = _cases()
    assert len(cases) == 43
    by_file: dict[str, int] = {}
    for entry in cases.values():
        by_file[entry["source"]] = by_file.get(entry["source"], 0) + 1
    assert by_file == {
        "candidates.json": 8,
        "overlay.json": 2,
        "ladders.json": 28,
        "overlay-ladders.json": 4,
        "control.json": 1,
    }
    for case_id, entry in cases.items():
        assert entry["attempts"] == (0,), case_id
        assert entry["effects"], case_id
        for effect in entry["effects"]:
            assert effect.name
            assert isinstance(effect.params, dict)


def test_evidence_declares_version_split_cases_and_scope() -> None:
    """Evidence names the tune split, all case files and the required sections."""
    evidence = _evidence()
    assert evidence["version"] == "v0.2.0"
    assert evidence["split"] == "tune"
    assert evidence["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert evidence["cases"] == [f"calibration/cases/v0.2.0/{name}" for name in CASE_FILES]
    for key in (
        "families",
        "rejected_effects",
        "combinations",
        "range_validation",
        "ladders",
        "control",
        "results",
        "overlay",
        "overlay_applied_runs",
        "baseline",
        "budget",
        "deterministic_repeat",
        "contact_sheets",
        "external",
        "rerun_commands",
    ):
        assert key in evidence, key


def test_families_are_solo_slot_options_with_zero_budget() -> None:
    """Families are eight solo slot candidates with zero similarity budget."""
    evidence = _evidence()
    families = evidence["families"]
    assert {family["id"] for family in families} == {
        "family/color-grade",
        "family/audio-rate",
        "family/audio-midrange-echo",
        "family/overlay-min",
        "family/overlay-max",
        "family/segment-speed",
        "family/speed",
        "family/frame-repeat",
    }
    for family in families:
        assert family["status"] == "candidate"
        assert family["evidence"] == "calibration/reports/v0.2.0/evidence.json"
        assert family["budget"] == 0.0
        assert family["description"]
        effects = _effects(family)
        assert effects
        assert {effect["name"] for effect in effects} <= set().union(*SLOTS.values())


def test_runs_split_and_results_match_case_ids() -> None:
    """Every result entry splits runs into successes and failures and matches a case."""
    evidence = _evidence()
    cases = _cases()
    results = evidence["results"]
    assert results["runs"] == results["successes"] + results["failures"]
    assert results["runs"] == sum(entry["runs"] for entry in results["cases"].values())
    assert set(results["cases"]) == set(cases)
    for entry in results["cases"].values():
        assert entry["source_case_file"].startswith("calibration/cases/v0.2.0/")
        assert entry["runs"] == entry["successes"] + entry["failures"]
        if entry["failures"]:
            assert entry["failure_reasons"]
        for metric in entry["metrics"]:
            assert metric in {
                "output_video_bitrate_kbps",
                "output_audio_bitrate_kbps",
                "output_size_bytes",
                "audio_integrated_lufs",
                "audio_peak_dbfs",
                "audio_rms_dbfs",
            }
    for name, totals in results["case_files"].items():
        assert name in CASE_FILES
        assert totals["runs"] == totals["successes"] + totals["failures"]
    assert {name: totals["runs"] for name, totals in results["case_files"].items()} == {
        "candidates.json": 64,
        "overlay.json": 16,
        "ladders.json": 224,
        "overlay-ladders.json": 32,
        "control.json": 8,
    }
    assert results["runs"] == 344
    assert sum(totals["runs"] for totals in results["case_files"].values()) == results["runs"]


def test_ladders_cover_range_and_endpoints_per_solo_option() -> None:
    """Each solo option has a 4-6 step ladder with the declared aggressive endpoints."""
    evidence = _evidence()
    ladders = {ladder["id"]: ladder for ladder in evidence["ladders"]}
    assert set(ladders) == {*LADDER_ENDPOINTS, "ladder-audio-midrange-echo"}
    for ladder in ladders.values():
        assert 4 <= len(ladder["values"]) <= 6, ladder["id"]
        assert ladder["slot"] in SLOTS
        assert ladder["family_id"].startswith("family/")
        assert ladder["runs"] == ladder["successes"] + ladder["failures"]
        assert ladder["status"] == "passed"
        for value in ladder["values"]:
            assert value["case_id"].startswith("ladder-")
            assert value["effects"]
            assert value["runs"] == value["successes"] + value["failures"]
    for ladder_id, (low_key, high_key, low, high) in LADDER_ENDPOINTS.items():
        values = ladders[ladder_id]["values"]
        lows = [
            effect["params"].get(low_key)
            for value in values
            for effect in value["effects"]
            if low_key in effect["params"]
        ]
        highs = [
            effect["params"].get(high_key)
            for value in values
            for effect in value["effects"]
            if high_key in effect["params"]
        ]
        assert lows and highs, ladder_id
        assert min(lows) == low, ladder_id
        assert max(highs) == high, ladder_id
    assert (
        ladders["ladder-frame-repeat"]["values"][0]["effects"][0]["params"][
            "frame_repeat_probability_min"
        ]
        == 0.1
    )
    assert (
        ladders["ladder-frame-repeat"]["values"][-1]["effects"][0]["params"][
            "frame_repeat_probability_max"
        ]
        == 0.25
    )
    midrange = ladders["ladder-audio-midrange-echo"]["values"]
    assert len(midrange) == 4
    assert sum(ladder["runs"] for ladder in ladders.values()) == 256
    assert sum(ladder["runs"] for ladder in ladders.values() if ladder["slot"] != "overlay") == 224
    assert ladders["ladder-overlay"]["runs"] == 32
    assert ladders["ladder-frame-repeat"]["runs"] == 32
    pairs = [
        (
            value["effects"][0]["params"]["audio_midrange_probability_min"],
            value["effects"][1]["params"]["audio_echo_probability_min"],
        )
        for value in midrange
    ]
    assert pairs[0] == (0.2, 0.15)
    assert pairs[-1] == (0.4, 0.3)


def test_control_covers_all_slots_at_maximum_with_overlay_apply() -> None:
    """Control uses one max option per each of the nine slots and overlay applies."""
    evidence = _evidence()
    control = evidence["control"]
    assert control["case_id"] == "control-max-slots"
    assert control["runs"] == control["successes"] + control["failures"]
    assert control["failures"] == 0
    assert control["overlay_applied_runs"] == control["runs"]
    assert control["external_output"] is True
    effects = _effects(control)
    names = [effect["name"] for effect in effects]
    assert set(names) == CONTROL_EFFECTS
    covered = {slot for slot, effects in SLOTS.items() if effects & set(names)}
    assert covered == set(SLOTS)
    assert names.index("segment_speed") < names.index("speed")
    assert names.index("segment_speed") < names.index("frame_repeat")
    params = {effect["name"]: effect["params"] for effect in effects}
    assert params["contrast"]["contrast_min"] == params["contrast"]["contrast_max"] == 1.06
    assert params["gamma"]["gamma_min"] == params["gamma"]["gamma_max"] == 1.06
    assert params["noise_grain"]["noise_grain_probability_min"] == 1.0
    assert (
        params["noise_grain"]["noise_grain_min"] == params["noise_grain"]["noise_grain_max"] == 18
    )
    assert params["crop_zoom"]["crop_zoom_min"] == params["crop_zoom"]["crop_zoom_max"] == 10.0
    assert params["segment_speed"]["factor_min"] == params["segment_speed"]["factor_max"] == 1.1
    assert params["speed"]["speed_min"] == params["speed"]["speed_max"] == 1.05
    assert params["frame_repeat"]["frame_repeat_probability_min"] == 0.25
    assert params["frame_repeat"]["frame_repeat_probability_max"] == 0.25
    assert params["overlay"]["overlay_probability_min"] == 1.0
    assert params["overlay"]["overlay_require_asset"] is True
    assert params["overlay"]["overlay_chromakey_enabled"] is True
    assert params["overlay"]["overlay_chromakey_similarity"] == 0.05
    assert params["audio_midrange"]["audio_midrange_probability_min"] == 0.4
    assert params["audio_echo"]["audio_echo_probability_min"] == 0.3
    assert params["encoding"]["crf_min"] == params["encoding"]["crf_max"] == 28
    assert params["encoding"]["audio_bitrate_min"] == params["encoding"]["audio_bitrate_max"] == 96
    assert params["encoding"]["faststart"] is True

    overlay = evidence["overlay"]["control-max-slots"]
    assert overlay["apply"] == control["runs"]
    assert overlay["skip"] == 0
    assert "cal-a" in overlay["asset_ids"]
    assert overlay["manifest_sha256"] == [
        "2510557f4b81af6a812cdc18042759ac1464d4e972f76a3cd2112dc28677e3f7"
    ]


def test_overlay_max_applies_the_calibrated_asset() -> None:
    """Overlay max and control runs apply cal-a with the manifest digest."""
    evidence = _evidence()
    entry = evidence["overlay"]["candidate-overlay-max"]
    assert entry["runs"] == entry["apply"] + entry["skip"]
    assert entry["skip"] == 0
    assert entry["asset_ids"] == ["cal-a"]
    applied = [
        run for run in evidence["overlay_applied_runs"] if run["case_id"] == "candidate-overlay-max"
    ]
    assert len(applied) == entry["apply"]
    for run in applied:
        assert run["decision"] == "apply"
        assert run["asset_id"] == "cal-a"
        assert run["manifest_sha256"] == entry["manifest_sha256"][0]
    allowed_skips = {"probability_skip"}
    for case_id, case_entry in evidence["overlay"].items():
        assert case_entry["runs"] == case_entry["apply"] + case_entry["skip"], case_id
        assert set(case_entry["skip_reasons"]) <= allowed_skips, case_id


def test_combinations_and_range_validation_are_separate_from_families() -> None:
    """Cross-slot combinations stay in combinations and bounds cover candidate cases."""
    evidence = _evidence()
    family_ids = {family["id"] for family in evidence["families"]}
    combinations = {entry["case_id"]: entry for entry in evidence["combinations"]}
    assert combinations.keys() == {
        "candidate-segment-speed-audio-rate",
        "candidate-speed-frame-repeat",
    }
    assert not set(combinations) & family_ids
    for entry in combinations.values():
        assert entry["status"] in {"candidate", "rejected"}
        assert entry["runs"] == entry["successes"] + entry["failures"]
        assert entry["metrics"]
        assert entry["id"] not in family_ids
    segment = evidence["range_validation"]["candidate-segment-speed"]
    assert segment["bounds"]["factor_min"] == 0.9
    assert segment["bounds"]["factor_max"] == 1.1
    for case_id, entry in evidence["range_validation"].items():
        assert entry["case_id"] == case_id
        assert entry["runs"] == entry["successes"] + entry["failures"]
        assert entry["bounds"]


def test_baseline_and_budget_record_actual_integrity_values() -> None:
    """Baseline carries the actual tune totals and the budget is zero."""
    evidence = _evidence()
    baseline = evidence["baseline"]
    assert baseline["judge_version"] == "2026-12-21.1"
    assert baseline["split"] == "tune"
    assert baseline["profiles"] == 10
    assert baseline["copies"] == 1
    assert baseline["comparisons"] == 80
    assert baseline["render_errors"] == 0
    assert baseline["unverified"] == 0
    assert baseline["judge_errors"] == 0
    assert baseline["passed"] + baseline["failed"] == baseline["comparisons"]
    assert isinstance(baseline["failure_codes"], dict)
    if baseline["failed"]:
        assert baseline["failure_codes"]
    assert baseline["ok"] is True

    budget = evidence["budget"]
    assert budget["is_gate"] is False
    assert "budget = 0.0" in budget["formula"]
    assert "content-id" in budget["note"]
    repeat = evidence["deterministic_repeat"]
    assert set(repeat) == {"checked", "target", "seed", "result"}
    assert repeat["checked"] is True
    assert repeat["target"]
    assert isinstance(repeat["seed"], int)
    assert "contact_sheets" in evidence
    assert evidence["contact_sheets"] == {
        "generated_in_external_output": True,
        "committed": False,
        "location": "external_output",
    }
    assert evidence["external"]["content_id_judge_version"] == "2026-12-21.1"
    assert len(evidence["rerun_commands"]) == 6


def test_evidence_excludes_similarity_tokens_and_absolute_paths() -> None:
    """Committed evidence and this test stay free of similarity tokens and host paths."""
    forbidden = (
        "ss" + "im",
        "ps" + "nr",
        "vm" + "af",
        "face_" + "preservation",
        "face_" + "crop",
        "vm" + "af_skipped",
        "vm" + "af_skip_reasons",
        "qc_" + "skips",
    )
    evidence_text = EVIDENCE_JSON.read_text(encoding="utf-8").lower()
    markdown_text = EVIDENCE_MD.read_text(encoding="utf-8").lower()
    test_text = Path(__file__).read_text(encoding="utf-8").lower()
    markers = ("/ho" + "me/", "." + "mp4", "base" + "64", "/t" + "mp/")
    for text_name, text in (
        ("evidence.json", evidence_text),
        ("evidence.md", markdown_text),
        ("test", test_text),
    ):
        for token in forbidden:
            assert token not in text, (text_name, token)
        for marker in markers:
            assert marker not in text, (text_name, marker)
    assert EVIDENCE_JSON.stat().st_size < 200_000
    assert EVIDENCE_MD.stat().st_size < 100_000
    for value in _walk(_evidence()):
        if isinstance(value, str):
            assert not value.startswith("/")
