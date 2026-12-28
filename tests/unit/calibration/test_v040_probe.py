"""Committed v0.4.0 blind audio probe case and report invariants."""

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
_AUDIO_EFFECTS = set(AUDIO_EFFECT_DEFINITIONS) | {"audio_replace"}
_REPLACE_STRENGTHS = {
    "probe-audio-replace-weak": 0.4,
    "probe-audio-replace-medium": 0.7,
    "probe-audio-replace-strong": 1.0,
}
_SOLO_CASES = {
    "probe-audio-pitch-strong",
    "probe-audio-rate-strong",
    "probe-audio-volume-strong",
    "probe-audio-bass-strong",
    "probe-audio-midrange-strong",
    "probe-audio-treble-strong",
    "probe-audio-echo-strong",
    "probe-audio-reverb-strong",
    "probe-audio-noise-strong",
    "probe-audio-stereo-swap-strong",
    "probe-audio-phaser-strong",
    "probe-audio-stereo-widen-strong",
    "probe-loudnorm-strong",
    "probe-audio-spectral-poison-strong",
}
_COMBOS = {
    "probe-combo-audio-replace-strong",
    "probe-combo-audio-replace-eq",
    "probe-combo-audio-pitch-rate",
    "probe-combo-audio-spectral-stereo",
}
_SKIP_REASONS = {
    "probability_skip",
    "channel_skip",
    "zero_strength",
    "disabled_by_default",
    "mono_source",
    "stereo_only",
    "mutex_echo",
    "nyquist_exceeded",
    "no_audio",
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
)


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_document() -> dict[str, Any]:
    return _load(_CASES / "probe.json")


def _report() -> dict[str, Any]:
    return _load(_REPORTS / "probe.json")


def _effect_names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def test_probe_cases_load_and_cover_all_audio_effects() -> None:
    """The committed case file carries 17 solo and 4 combo audio recipes."""
    document = _case_document()
    assert "params" not in document
    assert len(document["cases"]) == 21

    cases = load_cases(_CASES / "probe.json")
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids)) == 21
    assert all(case.attempts == (0,) for case in cases)
    assert all(case.effects for case in cases)

    by_id = {case["id"]: case for case in document["cases"]}
    assert set(by_id) == set(_REPLACE_STRENGTHS) | _SOLO_CASES | _COMBOS
    for case_id, case in by_id.items():
        names = _effect_names(case)
        assert len(names) == len(set(names)), f"{case_id} duplicates an effect"
        assert set(names) <= _AUDIO_EFFECTS, f"{case_id} carries a non-audio effect"
        if case_id in _SOLO_CASES:
            assert len(names) == 1
            assert case_id == f"probe-{names[0].replace('_', '-')}-strong"
    for case_id in _COMBOS:
        assert len(_effect_names(by_id[case_id])) >= 2

    covered = {effect.name for case in load_cases(_CASES / "probe.json") for effect in case.effects}
    assert covered == _AUDIO_EFFECTS
    assert len(covered) == 15

    text = (_CASES / "probe.json").read_text(encoding="utf-8")
    assert "/" not in text
    assert ".mp4" not in text
    assert "base64" not in text


def test_audio_replace_solo_cases_are_strong_and_required() -> None:
    """Weak, medium and strong replacement run deterministically from assets."""
    by_id = {case["id"]: case for case in _case_document()["cases"]}
    for case_id, strength in _REPLACE_STRENGTHS.items():
        params = by_id[case_id]["effects"][0]["params"]
        assert params["audio_replace_enabled"] is True
        assert params["audio_replace_dir"] == "audio"
        assert params["audio_replace_required"] is True
        assert params["audio_replace_probability_min"] == 1.0
        assert params["audio_replace_probability_max"] == 1.0
        assert params["audio_replace_channel_skip_min"] == 0.0
        assert params["audio_replace_channel_skip_max"] == 0.0
        assert params["audio_replace_strength_min"] == strength
        assert params["audio_replace_strength_max"] == strength


def test_audio_replace_is_first_in_every_combo_that_uses_it() -> None:
    """A replacement pre-pass is first and appears once per combo."""
    by_id = {case["id"]: case for case in _case_document()["cases"]}
    for case_id in _COMBOS:
        names = _effect_names(by_id[case_id])
        if "audio_replace" not in names:
            continue
        assert names.count("audio_replace") == 1
        assert names.index("audio_replace") == 0
        params = by_id[case_id]["effects"][0]["params"]
        assert params["audio_replace_strength_min"] == 1.0
        assert params["audio_replace_strength_max"] == 1.0
        assert params["audio_replace_probability_min"] == 1.0
        assert params["audio_replace_probability_max"] == 1.0
        assert params["audio_replace_channel_skip_min"] == 0.0
        assert params["audio_replace_channel_skip_max"] == 0.0


def test_probe_report_matrix_and_totals_are_consistent() -> None:
    """The committed matrix covers every case/video pair with allowed codes only."""
    report = _report()
    assert report["version"] == "v0.4.0"
    assert report["case_file"] == "calibration/cases/v0.4.0/probe.json"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["copies"] == 1
    assert isinstance(report["judge_version"], str) and report["judge_version"]
    assert report["counts"] == {"cases": 21, "videos": 8, "comparisons": 168}
    assert "audio_fingerprint_match" in report["candidate_rule"]

    cases = {case["id"]: case for case in _case_document()["cases"]}
    report_by_id = {case["case_id"]: case for case in report["cases"]}
    assert set(report_by_id) == set(cases)

    code_totals: Counter[str] = Counter()
    for case_id, case in cases.items():
        row = report_by_id[case_id]
        names = _effect_names(case)
        assert row["effects"] == names
        assert row["params"] == {effect["name"]: effect["params"] for effect in case["effects"]}
        assert row["kind"] == ("combo" if case_id in _COMBOS else "solo")
        matrix = row["matrix"]
        assert [entry["video_id"] for entry in matrix] == list(_TUNE_VIDEOS)
        assert row["comparisons"] == len(_TUNE_VIDEOS)
        passed = sum(1 for entry in matrix if entry["status"] == "passed")
        failed = sum(1 for entry in matrix if entry["status"] == "failed")
        assert row["passed"] == passed
        assert row["failed"] == failed
        assert passed + failed == row["comparisons"]
        observed: Counter[str] = Counter()
        for entry in matrix:
            assert entry["category"] == entry["video_id"].split("/", 1)[0]
            assert entry["status"] in {"passed", "failed"}
            assert set(entry["failure_codes"]) <= _ALLOWED_CODES
            observed.update(entry["failure_codes"])
        expected_codes = {code: observed.get(code, 0) for code in _ALLOWED_CODES}
        assert row["failure_codes"] == expected_codes
        assert row["video_fingerprint_count"] == expected_codes["video_fingerprint_match"]
        assert row["audio_fingerprint_count"] == expected_codes["audio_fingerprint_match"]
        candidate = any(
            entry["status"] == "passed" or "audio_fingerprint_match" not in entry["failure_codes"]
            for entry in matrix
        )
        assert row["audio_candidate"] is candidate
        code_totals.update(expected_codes)

    assert report["candidates"] == sorted(
        case["case_id"] for case in report["cases"] if case["audio_candidate"]
    )
    assert report["candidates"] == [
        "probe-audio-replace-medium",
        "probe-audio-replace-strong",
        "probe-combo-audio-replace-eq",
    ]
    assert report["totals"]["comparisons"] == sum(case["comparisons"] for case in report["cases"])
    assert report["totals"]["passed"] == sum(case["passed"] for case in report["cases"])
    assert report["totals"]["failed"] == sum(case["failed"] for case in report["cases"])
    assert report["totals"]["failure_codes"] == {
        code: code_totals.get(code, 0) for code in _ALLOWED_CODES
    }
    assert report["totals"]["comparisons"] == 168
    assert report["totals"]["passed"] + report["totals"]["failed"] == 168
    assert report["totals"]["unverified"] == 0
    assert report["totals"]["judge_errors"] == 0
    assert report["totals"]["render_errors"] == 0


def test_probe_report_records_integrity_skips_and_replacement_facts() -> None:
    """QC, skips and the applied weak/medium/strong replacements are explicit."""
    report = _report()
    assert report["qc"] == {"runs": 168, "passed": 168, "failed": 0}

    skips = report["skips"]
    by_case = skips["by_case"]
    assert set(by_case) <= {case["case_id"] for case in report["cases"]}
    total: Counter[str] = Counter()
    for counter in by_case.values():
        assert set(counter) <= _SKIP_REASONS
        total.update(counter)
    assert skips["total"] == dict(sorted(total.items()))
    checked = skips["checked"]
    for reason in ("mono_source", "stereo_only", "mutex_echo", "nyquist_exceeded"):
        assert reason in checked
    assert checked["mono_source"] == 0
    assert checked["mutex_echo"] == 0
    assert checked["nyquist_exceeded"] == total["nyquist_exceeded"]

    for label, strength in (
        ("weak", 0.4),
        ("medium", 0.7),
        ("strong", 1.0),
    ):
        facts = report["audio_replace"][label]
        assert facts["case_id"] == f"probe-audio-replace-{label}"
        assert facts["configured_strength"] == strength
        assert facts["runs"] == 8
        assert facts["applied"] == 8
        assert facts["observed_strengths"] == [strength]
        assert facts["skip_reasons"] == {}

    external = report["external"]
    for key in (
        "corpus_dir",
        "assets_dir",
        "content_id_dir",
        "ffmpeg_dir",
        "uv_cache_dir",
        "heavy_lock",
        "output_dir",
    ):
        assert external[key].startswith("$")
    assert report["judge_version"] == "2026-12-21.1"

    commands = report["rerun_commands"]
    assert len(commands) == 2
    assert "calibration sweep" in commands[0]
    assert "--no-contact-sheets" in commands[0]
    assert "calibration baseline" in commands[1]
    assert all("$" in command for command in commands)
    assert all("--split tune" in command for command in commands)


def test_probe_report_has_no_quality_tokens_or_absolute_paths() -> None:
    """Both committed reports stay compact and free of scores, media and paths."""
    json_path = _REPORTS / "probe.json"
    markdown_path = _REPORTS / "probe.md"
    assert json_path.stat().st_size < 200 * 1024
    assert markdown_path.stat().st_size < 100 * 1024
    for path in (json_path, markdown_path, _CASES / "probe.json"):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"


def test_v030_probe_artifacts_stay_frozen() -> None:
    """The previous version's probe case and report remain untouched."""
    cases = _load(_ROOT / "calibration" / "cases" / "v0.3.0" / "probe.json")
    report = _load(_ROOT / "calibration" / "reports" / "v0.3.0" / "probe.json")
    assert len(cases["cases"]) == 36
    assert report["version"] == "v0.3.0"
    assert len(report["cases"]) == 37
