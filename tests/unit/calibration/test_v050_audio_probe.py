"""Committed v0.5.0 full audio cascade probe case and report invariants."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.5.0" / "probe-audio.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.5.0"
_ALLOWED_CODES = {"video_fingerprint_match", "audio_fingerprint_match"}
_ALLOWED_EFFECTS = {
    "audio_pitch",
    "audio_rate",
    "audio_volume",
    "audio_bass",
    "audio_midrange",
    "audio_treble",
    "audio_echo",
    "audio_reverb",
    "audio_phaser",
    "audio_stereo_swap",
    "audio_stereo_widen",
    "loudnorm",
    "audio_spectral_poison",
}
_FORBIDDEN_EFFECTS = {
    "audio_replace",
    "audio_noise",
    "audio_time_warp",
    "dct_perturb",
    "pixel_perturb",
    "rotate",
    "pip_composite",
}
_ALLOWED_SKIPS = {
    "mono_source",
    "stereo_only",
    "mutex_echo",
    "nyquist_exceeded",
    "no_audio",
}
_FORBIDDEN_TOKENS = (
    "score",
    "threshold",
    "similarity",
    "ssim",
    "psnr",
    "vmaf",
    "face_preservation",
    "face_crop",
    "/home/",
    "/tmp/",
    ".mp4",
    "base64",
)


def _words(raw: str) -> list[str]:
    return raw.split()  # noqa: SIM905 - keep recipe order readable


_TUNE_VIDEOS = tuple(
    _words(
        "voice/53_02_04 voice/53_02_05 voice/53_02_06 music/009 "
        "music/010 music/011 music/022 music/023"
    )
)

_CASCADES = {
    "probe-audio-v050-cascade-echo": _words(
        "audio_pitch audio_rate audio_volume audio_bass audio_midrange "
        "audio_treble audio_echo audio_phaser audio_stereo_swap "
        "audio_stereo_widen loudnorm audio_spectral_poison"
    ),
    "probe-audio-v050-cascade-reverb": _words(
        "audio_pitch audio_rate audio_volume audio_bass audio_midrange "
        "audio_treble audio_reverb audio_phaser audio_stereo_swap "
        "audio_stereo_widen loudnorm audio_spectral_poison"
    ),
    "probe-audio-v050-cascade-extreme-low": _words(
        "audio_pitch audio_rate audio_volume audio_bass audio_midrange "
        "audio_treble audio_reverb audio_phaser audio_stereo_swap "
        "audio_stereo_widen loudnorm audio_spectral_poison"
    ),
    "probe-audio-v050-cascade-extreme-high": _words(
        "audio_pitch audio_rate audio_volume audio_bass audio_midrange "
        "audio_treble audio_reverb audio_phaser audio_stereo_swap "
        "audio_stereo_widen loudnorm audio_spectral_poison"
    ),
    "probe-audio-v050-cascade-stereo-phaser": _words(
        "audio_pitch audio_rate audio_volume audio_bass audio_midrange "
        "audio_treble audio_echo audio_phaser audio_stereo_swap "
        "audio_stereo_widen loudnorm audio_spectral_poison"
    ),
}


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_document() -> dict[str, Any]:
    return _load(_CASES)


def _names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def _params(case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {effect["name"]: effect["params"] for effect in case["effects"]}


def _report_cases() -> dict[str, dict[str, Any]]:
    report = _load(_REPORTS / "probe-audio.json")
    return {row["case_id"]: row for row in report["cases"]}


def test_cases_load_and_cover_five_full_cascades() -> None:
    """Five unique recipes hold twelve existing audio effects each."""
    document = _case_document()
    assert len(document["cases"]) == 5
    cases = load_cases(_CASES)
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids)) == 5
    assert set(ids) == set(_CASCADES)
    assert all(case.attempts == (0,) for case in cases)
    by_id = {case["id"]: case for case in document["cases"]}
    for case_id, expected in _CASCADES.items():
        names = _names(by_id[case_id])
        assert names == expected, case_id
        assert len(names) == len(set(names)) == 12, case_id
        assert set(names) <= _ALLOWED_EFFECTS, case_id
        assert set(names) & _FORBIDDEN_EFFECTS == set(), case_id
    covered = {effect.name for case in cases for effect in case.effects}
    assert covered == _ALLOWED_EFFECTS


def test_cascade_params_force_application_and_clean_values() -> None:
    """Every gate is forced, echo and reverb never meet, and values stay audible."""
    for case in _case_document()["cases"]:
        names = _names(case)
        assert not {"audio_echo", "audio_reverb"} <= set(names), case["id"]
        for name in names:
            params = _params(case)[name]
            for key, value in params.items():
                if key.endswith("_probability_min"):
                    assert value == 1.0, (case["id"], key)
                    assert params[key[:-4] + "_max"] == 1.0, (case["id"], key)
                if key.endswith("_channel_skip_min") or key.endswith("_skip_min"):
                    assert value == 0.0, (case["id"], key)
                    assert params[key[:-4] + "_max"] == 0.0, (case["id"], key)
                if key.endswith("_enabled"):
                    assert value is True, (case["id"], key)
                assert "/" not in str(value) and ".mp4" not in str(value), (case["id"], key)
        params = _params(case)
        assert params["audio_volume"]["audio_volume_min"] > 0.0
        spectral = params["audio_spectral_poison"]
        freq_min = spectral["audio_spectral_poison_freq_min"]
        freq_max = spectral["audio_spectral_poison_freq_max"]
        assert freq_min < 16000.0
        assert freq_max < 16000.0
        assert freq_min <= freq_max
        loudnorm = params["loudnorm"]
        assert -20.0 <= loudnorm["loudnorm_i_min"] <= loudnorm["loudnorm_i_max"] <= -5.0
        assert -9.0 <= loudnorm["loudnorm_tp_min"] <= loudnorm["loudnorm_tp_max"] <= -1.0
        assert 1.0 <= loudnorm["loudnorm_lra_min"] <= loudnorm["loudnorm_lra_max"] <= 20.0
    low = _params({"effects": _case_document()["cases"][2]["effects"]})
    high = _params({"effects": _case_document()["cases"][3]["effects"]})
    assert low["audio_rate"]["audio_rate_min"] < high["audio_rate"]["audio_rate_min"]
    assert low["audio_pitch"]["audio_pitch_min"] < high["audio_pitch"]["audio_pitch_min"]
    assert low["audio_volume"]["audio_volume_min"] < high["audio_volume"]["audio_volume_min"]


def test_report_header_counts_and_case_rows() -> None:
    """The report keeps the committed recipes and eight tune videos per case."""
    report = _load(_REPORTS / "probe-audio.json")
    assert report["version"] == "v0.5.0"
    assert report["case_file"] == "calibration/cases/v0.5.0/probe-audio.json"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["copies"] == 1
    assert report["counts"] == {"cases": 5, "videos": 8, "comparisons": 40}
    assert isinstance(report["judge_version"], str) and report["judge_version"]
    cases = {case["id"]: case for case in _case_document()["cases"]}
    rows = _report_cases()
    assert set(rows) == set(cases)
    for case_id, case in cases.items():
        row = rows[case_id]
        assert row["effects"] == _names(case)
        assert row["params"] == _params(case)
        matrix = row["matrix"]
        assert row["comparisons"] == len(matrix) == 8
        assert {entry["video_id"] for entry in matrix} == set(_TUNE_VIDEOS)
        assert row["passed"] + row["failed"] + row["skipped"] == row["comparisons"]
        assert row["audio_candidate"] == (row["audio_broken"] > 0)
        assert row["both_candidate"] == (row["both_broken"] > 0)


def test_report_matrix_rules_and_totals_add_up() -> None:
    """Broken fingerprint counters follow the committed candidate rule."""
    report = _load(_REPORTS / "probe-audio.json")
    totals = report["totals"]
    codes_total: Counter[str] = Counter()
    for row in report["cases"]:
        video_broken = audio_broken = both_broken = 0
        observed: Counter[str] = Counter()
        for entry in row["matrix"]:
            assert entry["category"] == entry["video_id"].split("/", 1)[0]
            assert entry["status"] in {"passed", "failed", "skipped"}
            assert set(entry["failure_codes"]) <= _ALLOWED_CODES
            observed.update(entry["failure_codes"])
            if entry["status"] == "skipped":
                continue
            missing_video = "video_fingerprint_match" not in entry["failure_codes"]
            missing_audio = "audio_fingerprint_match" not in entry["failure_codes"]
            video_broken += int(missing_video)
            audio_broken += int(missing_audio)
            both_broken += int(missing_video and missing_audio)
        assert row["video_fingerprint_count"] == observed["video_fingerprint_match"]
        assert row["audio_fingerprint_count"] == observed["audio_fingerprint_match"]
        assert row["video_broken"] == video_broken
        assert row["audio_broken"] == audio_broken
        assert row["both_broken"] == both_broken
        assert row["passed"] == sum(1 for e in row["matrix"] if e["status"] == "passed")
        assert row["failed"] == sum(1 for e in row["matrix"] if e["status"] == "failed")
        assert row["skipped"] == sum(1 for e in row["matrix"] if e["status"] == "skipped")
        codes_total.update(observed)
    assert totals["comparisons"] == sum(row["comparisons"] for row in report["cases"]) == 40
    assert totals["passed"] == sum(row["passed"] for row in report["cases"])
    assert totals["failed"] == sum(row["failed"] for row in report["cases"])
    assert totals["skipped"] == sum(row["skipped"] for row in report["cases"])
    assert totals["comparisons"] == totals["passed"] + totals["failed"] + totals["skipped"]
    expected_codes = {code: codes_total.get(code, 0) for code in _ALLOWED_CODES}
    assert totals["failure_codes"] == expected_codes
    assert report["aggregates"]["failure_codes"] == expected_codes
    assert totals["audio_candidates"] == sum(1 for row in report["cases"] if row["audio_candidate"])
    assert totals["both_candidates"] == sum(1 for row in report["cases"] if row["both_candidate"])
    candidates = report["candidates"]
    assert candidates["audio_candidate_cases"] == [
        row["case_id"] for row in report["cases"] if row["audio_candidate"]
    ]
    assert candidates["both_candidate_cases"] == [
        row["case_id"] for row in report["cases"] if row["both_candidate"]
    ]
    assert candidates["audio_candidate"] == totals["audio_candidates"]
    assert candidates["both_candidate"] == totals["both_candidates"]


def test_report_application_and_skips_are_recorded() -> None:
    """Every forced effect is accounted for and only honest skips remain."""
    report = _load(_REPORTS / "probe-audio.json")
    application = report["application"]
    assert application["forced_probability"] == 1.0
    assert application["forced_channel_skip"] == 0.0
    for row in report["cases"]:
        applied = row["applied"]
        skipped = row["skips"]
        assert set(applied) <= set(row["effects"])
        assert set(skipped) <= set(row["effects"])
        assert not set(applied) & set(skipped)
        assert set(applied) | set(skipped) == set(row["effects"])
        for effect in applied:
            assert applied[effect] == 8
        for effect, reasons in skipped.items():
            assert set(reasons) <= _ALLOWED_SKIPS, (row["case_id"], effect)
            assert sum(reasons.values()) <= 8


def test_report_external_and_rerun_contract() -> None:
    """External paths stay placeholders and reruns reproduce the two stages."""
    report = _load(_REPORTS / "probe-audio.json")
    external = report["external"]
    for key, value in external.items():
        if key != "content_id_judge_version":
            assert isinstance(value, str) and value.startswith("$"), key
    assert external["content_id_judge_version"] == report["judge_version"]
    commands = report["rerun_commands"]
    assert len(commands) == 2
    assert all("$" in command and "--split tune" in command for command in commands)
    assert "calibration sweep" in commands[0] and "--no-contact-sheets" in commands[0]
    assert "calibration baseline" in commands[1] and "--renders-dir" in commands[1]
    assert "--copies 1" in commands[1] and "--timeout 120" in commands[1]


def test_committed_artifacts_have_no_scores_paths_or_media() -> None:
    """Case and report files stay compact and free of forbidden tokens."""
    assert (_REPORTS / "probe-audio.json").stat().st_size < 200 * 1024
    assert (_REPORTS / "probe-audio.md").stat().st_size < 100 * 1024
    for path in (_CASES, _REPORTS / "probe-audio.json", _REPORTS / "probe-audio.md"):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"
