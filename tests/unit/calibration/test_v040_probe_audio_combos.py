"""Committed v0.4.0 probe-v2 case and report invariants."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases
from video_uniq_engine.effects.audio import AUDIO_EFFECT_DEFINITIONS

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.4.0"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.4.0"
_ALLOWED = {"video_fingerprint_match", "audio_fingerprint_match"}
_VIDEO_IDS = (
    "voice/53_02_04 voice/53_02_05 voice/53_02_06 music/009 music/010 music/011 music/022 music/023"
)
_VIDEOS = _VIDEO_IDS.split()
_COMBO_EFFECTS = {
    "probe-v2-combo-volume-bass-treble-mid-loudnorm": (
        "audio_volume audio_bass audio_treble audio_midrange loudnorm"
    ),
    "probe-v2-combo-pitch-rate-bass-treble-loudnorm": (
        "audio_pitch audio_rate audio_bass audio_treble loudnorm"
    ),
    "probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm": (
        "audio_reverb audio_noise audio_phaser audio_stereo_swap audio_stereo_widen loudnorm"
    ),
}
_COMBOS = {case_id: effects.split() for case_id, effects in _COMBO_EFFECTS.items()}
_EXTREMES = {"probe-v2-extreme-low", "probe-v2-extreme-high"}
_EFFECTS = set(AUDIO_EFFECT_DEFINITIONS)
_SKIP_REASONS = (
    "probability_skip channel_skip zero_strength disabled_by_default mono_source "
    "stereo_only mutex_echo nyquist_exceeded no_audio"
)
_SKIPS = set(_SKIP_REASONS.split())
_FORBIDDEN_TOKENS = (
    "ssim psnr vmaf face_preservation face_crop vmaf_skipped vmaf_skip_reasons "
    "qc_skips score threshold similarity /home/ .mp4 base64 /tmp/ audio_replace"
)
_FORBIDDEN = _FORBIDDEN_TOKENS.split()
_BOUNDS = (
    ("probe-v2-extreme-low", "audio_rate", "0.15"),
    ("probe-v2-extreme-low", "audio_volume", "0.5"),
    ("probe-v2-extreme-high", "loudnorm", "i -5"),
    ("probe-v2-extreme-high", "loudnorm", "tp -1"),
    ("probe-v2-extreme-low", "loudnorm", "lra 1"),
)


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cases() -> dict[str, dict[str, Any]]:
    return {case["id"]: case for case in _load(_CASES / "probe-v2.json")["cases"]}


def _report() -> dict[str, Any]:
    return _load(_REPORTS / "probe-v2.json")


def _names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def _params(case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {effect["name"]: effect["params"] for effect in case["effects"]}


def test_probe_v2_cases_load_and_cover_all_non_replace_audio_effects() -> None:
    """Five tune recipes cover every audio effect available to a profile."""
    document = _load(_CASES / "probe-v2.json")
    assert "params" not in document
    assert len(document["cases"]) == 5
    cases = load_cases(_CASES / "probe-v2.json")
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids)) == 5
    assert set(ids) == set(_COMBOS) | _EXTREMES
    assert all(case.attempts == (0,) for case in cases)
    assert all(case.effects for case in cases)
    by_id = _cases()
    for case_id, case in by_id.items():
        names = _names(case)
        assert len(names) == len(set(names)), f"{case_id} duplicates an effect"
        assert set(names) <= _EFFECTS, f"{case_id} carries a foreign effect"
    covered = {effect.name for case in cases for effect in case.effects}
    assert covered == _EFFECTS
    assert len(covered) == 14
    for case_id, expected in _COMBOS.items():
        assert _names(by_id[case_id]) == expected
    low = _names(by_id["probe-v2-extreme-low"])
    high = _names(by_id["probe-v2-extreme-high"])
    assert len(low) == len(high) == 13
    assert "audio_reverb" not in low and "audio_echo" in low
    assert "audio_echo" not in high and "audio_reverb" in high
    for names in (low, high):
        assert not {"audio_echo", "audio_reverb"} <= set(names)
    text = (_CASES / "probe-v2.json").read_text(encoding="utf-8")
    assert "/" not in text
    assert ".mp4" not in text
    assert "base64" not in text


def test_probe_v2_cases_force_application_and_stay_inside_schema() -> None:
    """Every gated effect is forced and extremes stay inside schema limits."""
    by_id = _cases()
    for case_id, case in by_id.items():
        for effect in case["effects"]:
            params = effect["params"]
            for key, forced in (("probability", 1.0), ("channel_skip", 0.0)):
                low = params.get(f"{effect['name']}_{key}_min")
                high = params.get(f"{effect['name']}_{key}_max")
                if low is None or high is None:
                    continue
                assert low == high == forced, f"{case_id} {effect['name']} {key}"
    low = _params(by_id["probe-v2-extreme-low"])
    high = _params(by_id["probe-v2-extreme-high"])
    assert (low["audio_pitch"]["audio_pitch_min"], high["audio_pitch"]["audio_pitch_max"]) == (
        0.5,
        2.0,
    )
    assert low["audio_rate"]["audio_rate_min"] == 0.15
    assert high["audio_rate"]["audio_rate_max"] == 3.0
    assert low["audio_volume"]["audio_volume_min"] == 0.5
    assert 0.0 < low["audio_volume"]["audio_volume_min"] < 1.0
    expected = (
        ("audio_bass", "audio_bass_min", -20.0),
        ("audio_bass", "audio_bass_max", 20.0),
        ("audio_midrange", "audio_midrange_min", -20.0),
        ("audio_midrange", "audio_midrange_max", 20.0),
        ("audio_treble", "audio_treble_min", -20.0),
        ("audio_treble", "audio_treble_max", 20.0),
        ("audio_noise", "audio_noise_level_min", 0.001),
        ("audio_noise", "audio_noise_level_max", 0.1),
        ("audio_stereo_widen", "audio_stereo_widen_min", 0.6),
        ("audio_stereo_widen", "audio_stereo_widen_max", 1.4),
        ("loudnorm", "loudnorm_i_min", -40.0),
        ("loudnorm", "loudnorm_lra_min", 1.0),
        ("loudnorm", "loudnorm_i_max", -5.0),
        ("loudnorm", "loudnorm_tp_max", -1.0),
        ("loudnorm", "loudnorm_lra_max", 20.0),
        ("audio_spectral_poison", "audio_spectral_poison_freq_min", 8000.0),
        ("audio_spectral_poison", "audio_spectral_poison_noise_level_min", 0.001),
        ("audio_spectral_poison", "audio_spectral_poison_freq_max", 15000.0),
        ("audio_spectral_poison", "audio_spectral_poison_noise_level_max", 0.1),
        ("audio_spectral_poison", "audio_spectral_poison_channel_skip_min", 0.0),
        ("audio_spectral_poison", "audio_spectral_poison_channel_skip_max", 0.0),
    )
    for name, key, value in expected:
        source = low if key.endswith("_min") else high
        assert source[name][key] == value, f"{name} {key}"
    for spectral in (low["audio_spectral_poison"], high["audio_spectral_poison"]):
        assert spectral["audio_spectral_poison_freq_max"] < 16000.0


def test_probe_v2_report_matrix_and_totals_are_consistent() -> None:
    """The committed matrix covers every case/video pair with allowed codes only."""
    report = _report()
    assert report["version"] == "v0.4.0"
    assert report["probe"] == "probe-v2"
    assert report["case_file"] == "calibration/cases/v0.4.0/probe-v2.json"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["copies"] == 1
    assert isinstance(report["judge_version"], str) and report["judge_version"]
    assert "audio_fingerprint_match" in report["candidate_rules"]["audio_candidate"]
    assert "video_fingerprint_match" in report["candidate_rules"]["both_candidate"]
    cases = _cases()
    rows = {case["case_id"]: case for case in report["cases"]}
    assert set(rows) == set(cases)
    totals_codes: Counter[str] = Counter()
    for case_id, case in cases.items():
        row = rows[case_id]
        assert row["effects"] == _names(case)
        assert row["params"] == _params(case)
        assert row["kind"] == ("combo" if case_id in _COMBOS else "extreme")
        matrix = row["matrix"]
        assert [entry["video_id"] for entry in matrix] == list(_VIDEOS)
        passed = sum(1 for entry in matrix if entry["status"] == "passed")
        assert (row["passed"], row["failed"]) == (passed, len(matrix) - passed)
        observed: Counter[str] = Counter()
        for entry in matrix:
            assert entry["category"] == entry["video_id"].split("/", 1)[0]
            assert entry["status"] in {"passed", "failed"}
            assert set(entry["failure_codes"]) <= _ALLOWED
            observed.update(entry["failure_codes"])
        both_broken = sum(not set(entry["failure_codes"]) for entry in matrix)
        expected = {code: observed.get(code, 0) for code in _ALLOWED}
        assert row["failure_codes"] == expected
        assert row["video_fingerprint_count"] == expected["video_fingerprint_match"]
        assert row["audio_fingerprint_count"] == expected["audio_fingerprint_match"]
        assert row["video_broken"] == 8 - row["video_fingerprint_count"]
        assert row["audio_broken"] == 8 - row["audio_fingerprint_count"]
        assert row["both_broken"] == both_broken
        audio_candidate = any(
            entry["status"] == "passed" or "audio_fingerprint_match" not in entry["failure_codes"]
            for entry in matrix
        )
        both_candidate = any(
            entry["status"] == "passed" or not _ALLOWED & set(entry["failure_codes"])
            for entry in matrix
        )
        assert row["audio_candidate"] is audio_candidate
        assert row["both_candidate"] is both_candidate
        totals_codes.update(expected)


def test_probe_v2_report_totals_and_candidates_are_consistent() -> None:
    """Totals, category aggregates and candidate lists follow the matrix."""
    report = _report()
    assert report["counts"] == {"cases": 5, "videos": 8, "comparisons": 40}
    totals_codes: Counter[str] = Counter()
    for row in report["cases"]:
        totals_codes.update(code for entry in row["matrix"] for code in entry["failure_codes"])
    candidates = report["candidates"]
    assert candidates["audio_candidate_cases"] == sorted(
        case["case_id"] for case in report["cases"] if case["audio_candidate"]
    )
    assert candidates["both_candidate_cases"] == sorted(
        case["case_id"] for case in report["cases"] if case["both_candidate"]
    )
    totals = report["totals"]
    assert totals["comparisons"] == sum(case["comparisons"] for case in report["cases"]) == 40
    assert totals["passed"] == sum(case["passed"] for case in report["cases"])
    assert totals["failed"] == sum(case["failed"] for case in report["cases"])
    assert totals["failure_codes"] == {code: totals_codes.get(code, 0) for code in _ALLOWED}
    assert totals["unverified"] == totals["judge_errors"] == totals["render_errors"] == 0


def test_probe_v2_report_records_application_skips_and_bounds() -> None:
    """Applied effects, honest skips, bounds and reruns are explicit."""
    report = _report()
    assert report["qc"] == {"runs": 40, "passed": 40, "failed": 0}
    assert report["application"]["forced_probability"] == 1.0
    assert report["application"]["forced_channel_skip"] == 0.0
    skips = report["skips"]
    assert set(skips["by_case"]) <= {case["case_id"] for case in report["cases"]}
    total: Counter[str] = Counter()
    for counter in skips["by_case"].values():
        assert set(counter) <= _SKIPS
        total.update(counter)
    assert skips["total"] == dict(sorted(total.items()))
    checked = skips["checked"]
    assert set(_SKIPS) <= set(checked)
    assert checked["probability_skip"] == checked["channel_skip"] == 0
    assert checked["nyquist_exceeded"] == checked["mutex_echo"] == 0
    for row in report["cases"]:
        application = row["application"]
        assert set(application) == set(row["effects"])
        for outcome in application.values():
            assert outcome == "applied" or outcome in _SKIPS
            assert outcome not in {"probability_skip", "channel_skip"}
    assert report["judge_version"] == "2026-12-21.1"
    assert report["outcome"] == (
        "candidate_found"
        if report["candidates"]["audio_candidate"] or report["candidates"]["both_candidate"]
        else "needs-decision"
    )
    bounds = {
        (bound["case_id"], bound["effect"], bound["used_value"]) for bound in report["bounds"]
    }
    assert set(_BOUNDS) <= bounds
    floor = report["audible_floor"]
    assert floor["used_value"] == "0.15" and floor["volume"] == 0.5
    assert "audio_level" in floor["evidence"]
    assert len(report["external"]) == 8
    assert all(value.startswith("$") for value in report["external"].values())
    commands = report["rerun_commands"]
    assert len(commands) == 2
    assert "calibration sweep" in commands[0] and "--no-contact-sheets" in commands[0]
    assert "calibration baseline" in commands[1] and "--renders-dir" in commands[1]
    assert all("$" in command and "--split tune" in command for command in commands)


def test_probe_v2_report_has_no_quality_tokens_or_absolute_paths() -> None:
    """Both committed reports stay compact and free of scores, media and paths."""
    json_path = _REPORTS / "probe-v2.json"
    markdown_path = _REPORTS / "probe-v2.md"
    assert json_path.stat().st_size < 200 * 1024
    assert markdown_path.stat().st_size < 100 * 1024
    for path in (json_path, markdown_path, _CASES / "probe-v2.json"):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN:
            assert token not in text, f"{path.name} contains {token!r}"
    assert len(_load(_CASES / "probe.json")["cases"]) == 21
    assert len(_load(_CASES / "combo.json")["cases"]) == 4
    assert len(_load(_CASES / "ladders.json")["cases"]) == 3
