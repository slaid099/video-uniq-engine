"""Committed v0.5.0 combo case, report, size and verdict invariants."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from video_uniq_engine.calibration.cases import load_cases
from video_uniq_engine.schemas.effect.audio_params import (
    AudioModulationParams,
    AudioQuietBedParams,
)

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.5.0" / "combo.json"
_VIDEO_ALBUM = _ROOT / "calibration" / "cases" / "v0.5.0" / "video-album.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.5.0"
_REPORT_JSON = _REPORTS / "combo.json"
_REPORT_MD = _REPORTS / "combo.md"
_CASE_IDS = ("combo-v050-max", "combo-v050-b-weak")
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
_ALLOWED_CODES = {"video_fingerprint_match", "audio_fingerprint_match"}
_PREPASS = {"dct_perturb", "micro_cuts", "audio_replace"}
_FORBIDDEN_EFFECTS = {"edge_detect", "audio_time_warp", "audio_replace", "audio_noise"}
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
_SOURCE_BYTES = 3_782_355
_MAX_BYTES = 50_000_000
_LIMIT_BYTES = 7_564_710
_A_QUOTE = "Текущий эффект отклоняю целиком. Давай следующее."
_B_QUOTE = "Одобряю самый слабый."
_C_QUOTE = "Одобряю самый сильный."


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cases() -> list[dict[str, Any]]:
    return _load(_CASES)["cases"]


def _report() -> dict[str, Any]:
    return _load(_REPORT_JSON)


def _names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def _params(case: dict[str, Any], name: str) -> dict[str, Any]:
    for effect in case["effects"]:
        if effect["name"] == name:
            return effect["params"]
    raise AssertionError(f"{case['id']} has no {name} effect")


def _video_lever() -> list[dict[str, Any]]:
    album = _load(_VIDEO_ALBUM)["cases"]
    cascade = next(case for case in album if case["id"] == "video-album-cascade-all-no-edge")
    return list(cascade["effects"])


def test_case_file_has_two_combo_cases_with_one_first_prepass() -> None:
    """Two tune cases combine the approved video lever with one audio lever."""
    raw = _cases()
    assert [case["id"] for case in raw] == list(_CASE_IDS)
    loaded = load_cases(_CASES)
    assert [case.id for case in loaded] == list(_CASE_IDS)
    assert all(case.attempts == (0,) for case in loaded)
    assert len({case.id for case in loaded}) == 2
    video = _video_lever()
    audio = {"combo-v050-max": "audio_quiet_bed", "combo-v050-b-weak": "audio_modulation"}
    for case in raw:
        assert case["attempts"] == [0]
        names = _names(case)
        assert names == [effect["name"] for effect in video] + ["brightness", audio[case["id"]]]
        assert len(names) == len(set(names))
        assert names[0] == "dct_perturb"
        assert [name for name in names if name in _PREPASS] == ["dct_perturb"]
        assert not _FORBIDDEN_EFFECTS & set(names)
        assert names.index("brightness") < names.index(audio[case["id"]]) == len(names) - 1


def test_case_params_stay_inside_approved_bounds() -> None:
    """Video and audio parameters never exceed the user-approved maxima."""
    for case in _cases():
        brightness = _params(case, "brightness")
        assert brightness["brightness_min"] == brightness["brightness_max"] == 1.18
        rotate = _params(case, "rotate")
        assert 0.0 < rotate["rotate_max"] <= 4.0
        wobble = _params(case, "rotation_wobble")
        assert 0.0 < wobble["rotation_wobble_depth_max"] <= 2.0
        pip = _params(case, "pip_composite")
        assert pip["pip_composite_mode"] == "self_blur"
        assert pip["pip_require_asset"] is False
        assert pip["pip_skip_min"] == pip["pip_skip_max"] == 0.0
        assert pip["pip_self_blur_scale_min"] == pip["pip_self_blur_scale_max"] == 0.85
        assert 1.10 <= pip["pip_self_blur_zoom_min"] <= pip["pip_self_blur_zoom_max"] <= 1.30
        assert 30.0 <= pip["pip_self_blur_blur_sigma_min"] <= 50.0
        assert 30.0 <= pip["pip_self_blur_blur_sigma_max"] <= 50.0
        assert "pip_dir" not in pip

    quiet = AudioQuietBedParams.model_validate(
        _params(_cases()[0], "audio_quiet_bed"),
    )
    assert quiet.audio_quiet_bed_enabled is True
    assert quiet.audio_quiet_bed_probability_min == quiet.audio_quiet_bed_probability_max == 1.0
    assert quiet.audio_quiet_bed_level_min == quiet.audio_quiet_bed_level_max == 0.25

    modulation = AudioModulationParams.model_validate(
        _params(_cases()[1], "audio_modulation"),
    )
    assert modulation.audio_modulation_enabled is True
    assert modulation.audio_modulation_probability_min == 1.0
    assert modulation.audio_modulation_channel_skip_max == 0.0
    assert modulation.audio_modulation_depth_max == 0.2
    assert modulation.audio_modulation_rate_min == modulation.audio_modulation_rate_max == 4.0
    assert modulation.audio_modulation_echo_decay_max == 0.1
    assert modulation.audio_modulation_reverb_room_max == 0.15
    assert modulation.audio_modulation_compression_ratio_max == 2.5


def test_case_file_has_no_rejected_assets_or_paths() -> None:
    """The combo carries no rejected effect, noise, replacement, asset or path."""
    text = _CASES.read_text(encoding="utf-8").lower()
    for token in _FORBIDDEN_TOKENS:
        assert token not in text, token
    for token in ("audio_replace", "audio_noise", "time_warp", "pip_dir", "overlay"):
        assert token not in text, token
    assert '"pip_require_asset": false' in text
    assert '"pip_composite_mode": "self_blur"' in text
    with pytest.raises(ValidationError):
        AudioQuietBedParams.model_validate(
            {"audio_quiet_bed_level_min": 0.26, "audio_quiet_bed_level_max": 0.26},
        )


def test_audio_levers_record_the_user_verdicts_verbatim() -> None:
    """A stays rejected, B is approved weak and C is approved strong 25%."""
    report = _report()
    levers = {lever["lever"]: lever for lever in report["audio_levers"]}
    assert list(levers) == ["A", "B", "C"]
    assert levers["A"]["effect"] == "audio_time_warp"
    assert levers["A"]["status"] == "rejected"
    assert levers["A"]["verdict"] == _A_QUOTE
    assert levers["A"]["pr_state"] == "closed"
    assert levers["A"]["issue_state"] == "closed"
    assert levers["A"]["in_combo"] is False
    assert levers["B"]["effect"] == "audio_modulation"
    assert levers["B"]["status"] == "approved"
    assert levers["B"]["approved_strength"] == "weak"
    assert levers["B"]["verdict"] == _B_QUOTE
    assert levers["B"]["probe_status"] == "no_candidate"
    assert levers["B"]["probe_blocks_combo"] is False
    assert levers["B"]["pr_state"] == "merged"
    assert levers["C"]["effect"] == "audio_quiet_bed"
    assert levers["C"]["status"] == "approved"
    assert levers["C"]["approved_strength"] == "strong"
    assert levers["C"]["verdict"] == _C_QUOTE
    assert levers["C"]["values"]["audio_quiet_bed_level"] == 0.25
    assert levers["C"]["probe_blocks_combo"] is False
    assert levers["C"]["commit"].startswith("1d50967")
    references = report["approved_bounds"]["references"]
    assert "calibration/reports/v0.5.0/video-album.json" in references
    assert "calibration/reports/v0.5.0/audio-quiet-bed.json" in references
    assert "calibration/reports/v0.5.0/audio-modulation.json" in references
    assert "calibration/reports/v0.5.0/audio-album.json" not in references


def test_report_matrix_and_totals_are_consistent() -> None:
    """The 2x8 matrix, counts and both_fingerprints_broken match the run facts."""
    report = _report()
    assert report["version"] == "v0.5.0"
    assert report["work_order"] == "combo-probe"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["copies"] == 1
    assert report["judge_version"] == "2026-12-21.1"
    assert report["case_file"] == "calibration/cases/v0.5.0/combo.json"
    cases = {case["id"]: case for case in _cases()}
    rows = {row["case_id"]: row for row in report["cases"]}
    assert list(rows) == list(_CASE_IDS) == list(cases)
    both_total = passed_total = failed_total = 0
    for case_id, case in cases.items():
        row = rows[case_id]
        assert row["effects"] == _names(case)
        assert row["params"] == {effect["name"]: effect["params"] for effect in case["effects"]}
        assert [entry["video_id"] for entry in row["matrix"]] == list(_TUNE_VIDEOS)
        assert row["comparisons"] == len(_TUNE_VIDEOS) == 8
        passed = sum(entry["status"] == "passed" for entry in row["matrix"])
        failed = sum(entry["status"] == "failed" for entry in row["matrix"])
        assert row["passed"] == passed
        assert row["failed"] == failed
        assert passed + failed == row["comparisons"]
        codes: dict[str, int] = {}
        video_broken = audio_broken = both_broken = 0
        for entry in row["matrix"]:
            assert set(entry["failure_codes"]) <= _ALLOWED_CODES
            assert entry["category"] == entry["video_id"].split("/", 1)[0]
            assert entry["video_broken"] == (
                entry["status"] == "passed"
                or "video_fingerprint_match" not in entry["failure_codes"]
            )
            assert entry["audio_broken"] == (
                entry["status"] == "passed"
                or "audio_fingerprint_match" not in entry["failure_codes"]
            )
            assert entry["both_broken"] == (entry["video_broken"] and entry["audio_broken"])
            for code in entry["failure_codes"]:
                codes[code] = codes.get(code, 0) + 1
            video_broken += entry["video_broken"]
            audio_broken += entry["audio_broken"]
            both_broken += entry["both_broken"]
        assert row["failure_codes"] == {code: codes.get(code, 0) for code in _ALLOWED_CODES}
        assert row["video_fingerprint_count"] == codes.get("video_fingerprint_match", 0)
        assert row["audio_fingerprint_count"] == codes.get("audio_fingerprint_match", 0)
        assert row["video_broken"] == video_broken
        assert row["audio_broken"] == audio_broken
        assert row["both_broken"] == both_broken
        both_total += both_broken
        passed_total += passed
        failed_total += failed

    totals = report["totals"]
    assert totals["comparisons"] == 16
    assert totals["passed"] == passed_total == report["passed"]
    assert totals["failed"] == failed_total == report["failed"]
    assert totals["passed"] + totals["failed"] == totals["comparisons"]
    assert totals["unverified"] == totals["judge_errors"] == totals["render_errors"] == 0
    assert totals["video_broken"] == sum(row["video_broken"] for row in rows.values())
    assert totals["audio_broken"] == sum(row["audio_broken"] for row in rows.values())
    assert totals["both_broken"] == both_total
    assert totals["failure_codes"] == {
        code: sum(row["failure_codes"][code] for row in rows.values()) for code in _ALLOWED_CODES
    }
    assert report["aggregates"]["failure_codes"] == totals["failure_codes"]
    assert report["both_fingerprints_broken"] == (both_total > 0 or passed_total > 0)
    assert report["status"] in {"completed", "no_pass"}
    assert report["status"] != "needs-decision"


def test_report_size_format_and_qc_are_valid() -> None:
    """Every comparison keeps 1080x1920, integrity QC and strict size below L."""
    report = _report()
    assert report["size"]["max_output_bytes"] == _MAX_BYTES
    assert report["size"]["source"] == "default"
    assert report["size"]["review_clip"] == "voice/53_02_04"
    assert report["size"]["review_clip_source_bytes"] == _SOURCE_BYTES
    assert report["size"]["review_clip_limit_bytes"] == _LIMIT_BYTES
    videos = report["size"]["videos"]
    assert len(videos) == 16
    for row in videos:
        assert row["limit_bytes"] == min(_MAX_BYTES, 2 * row["source_bytes"])
        assert row["actual_bytes"] < row["limit_bytes"]
        assert row["cap_hit"] == (row["actual_bytes"] * 100 >= 95 * row["limit_bytes"])
    assert report["size"]["max_actual_bytes"] == max(row["actual_bytes"] for row in videos)
    assert report["size"]["cap_hit_count"] == sum(row["cap_hit"] for row in videos)
    assert report["format"] == {
        "width": 1080,
        "height": 1920,
        "aspect": "9:16",
        "passed": 16,
        "failed": 0,
    }
    assert report["qc"]["runs"] == report["qc"]["passed"] == 16
    assert report["qc"]["failed"] == 0
    assert report["qc"]["integrity_only"] is True
    assert "frame_size" in report["qc"]["checks"]
    assert "audio_level" in report["qc"]["checks"]
    assert report["totals"]["qc_passed"] == 16
    assert report["totals"]["qc_failed"] == 0


def test_reports_stay_compact_and_free_of_forbidden_tokens() -> None:
    """Committed artifacts carry no media, absolute paths or quality tokens."""
    assert _REPORT_JSON.stat().st_size < 200 * 1024
    assert _REPORT_MD.stat().st_size < 100 * 1024
    for path in (_CASES, _REPORT_JSON, _REPORT_MD):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"
    markdown = _REPORT_MD.read_text(encoding="utf-8")
    assert _A_QUOTE in markdown
    assert _B_QUOTE in markdown
    assert _C_QUOTE in markdown
    assert "does not block admission or release" in markdown
    assert "2×8" in markdown or "2x8" in markdown
