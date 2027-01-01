"""Committed v0.7.0 combo-tune case and report invariants.

Reads only committed JSON and Markdown: no FFmpeg, corpus, network or judge.
Checks the approved v0.6.0 lever bounds, engine pre-pass rules, the differing
audio sets and order, and the honest judge result, including the non-blocking
``both_fingerprints_broken=false`` and ``passed=0`` case.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from video_uniq_engine.calibration.cases import load_cases
from video_uniq_engine.schemas.effect.audio_params import (
    AudioChorusParams,
    AudioCompressionParams,
    AudioFlangerParams,
    AudioModulationParams,
    AudioQuietBedParams,
)

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.7.0" / "combo-tune.json"
_V060 = _ROOT / "calibration" / "cases" / "v0.6.0"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.7.0"
_REPORT_JSON = _REPORTS / "combo-tune.json"
_REPORT_MD = _REPORTS / "combo-tune.md"
_CASE_IDS = (
    "combo-v070-video-all5",
    "combo-v070-video-all5-reordered",
    "combo-v070-audio-all5",
    "combo-v070-video-new3",
    "combo-v070-video-modulation-quiet-bed",
    "combo-v070-new3-audio",
)
_STANDARD = (
    "audio_chorus",
    "audio_flanger",
    "audio_compression",
    "audio_modulation",
    "audio_quiet_bed",
)
_REORDERED = (
    "audio_quiet_bed",
    "audio_modulation",
    "audio_compression",
    "audio_flanger",
    "audio_chorus",
)
_NEW3 = ("audio_chorus", "audio_flanger", "audio_compression")
_BC = ("audio_modulation", "audio_quiet_bed")
_AUDIO = {
    "combo-v070-video-all5": _STANDARD,
    "combo-v070-video-all5-reordered": _REORDERED,
    "combo-v070-audio-all5": _STANDARD,
    "combo-v070-video-new3": _NEW3,
    "combo-v070-video-modulation-quiet-bed": _BC,
    "combo-v070-new3-audio": _NEW3,
}
_CASCADE = (
    "dct_perturb",
    "pixel_perturb",
    "ghost_composite",
    "particles",
    "frame_blend",
    "frame_ghosting",
    "gate_weave",
    "camera_jitter",
    "zoom_breathing",
    "unsharp",
    "curves",
    "rotate",
    "rotation_wobble",
    "pip_composite",
    "brightness",
)
_TUNE = (
    "voice/53_02_04",
    "voice/53_02_05",
    "voice/53_02_06",
    "music/009",
    "music/010",
    "music/011",
    "music/022",
    "music/023",
)
_CODES = {"video_fingerprint_match", "audio_fingerprint_match"}
_FORBIDDEN_EFFECTS = {
    "edge_detect",
    "audio_time_warp",
    "audio_replace",
    "audio_noise",
    "micro_cuts",
    "time_trim",
    "segment_speed",
    "noise_dust",
    "noise_main",
    "anoisesrc",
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
_ENGINE_PARAM_TOKENS = ("audio_compression_threshold_db",)
_SOURCE_BYTES = 3_782_355
_MAX_BYTES = 50_000_000
_LIMIT_BYTES = 7_564_710


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cases() -> list[dict[str, Any]]:
    return _load(_CASES)["cases"]


def _report() -> dict[str, Any]:
    return _load(_REPORT_JSON)


def _names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def _params(case: dict[str, Any], name: str) -> dict[str, Any]:
    return next(effect["params"] for effect in case["effects"] if effect["name"] == name)


def _forbidden_hits(text: str) -> list[str]:
    lowered = text.lower()
    for key in _ENGINE_PARAM_TOKENS:
        lowered = lowered.replace(key, "")
    return [token for token in _FORBIDDEN_TOKENS if token in lowered]


def _approved(name: str, case_id: str) -> dict[str, dict[str, Any]]:
    case = next(item for item in _load(_V060 / name)["cases"] if item["id"] == case_id)
    return {effect["name"]: effect["params"] for effect in case["effects"]}


def _broken(entry: dict[str, Any]) -> tuple[bool, bool]:
    codes = entry["failure_codes"]
    passed = entry["status"] == "passed"
    return passed or "video_fingerprint_match" not in codes, passed or (
        "audio_fingerprint_match" not in codes
    )


def test_case_file_has_six_combo_cases_with_one_first_prepass() -> None:
    raw = _cases()
    assert [case["id"] for case in raw] == list(_CASE_IDS)
    assert [case.id for case in load_cases(_CASES)] == list(_CASE_IDS)
    for case in raw:
        names = _names(case)
        assert case["attempts"] == [0]
        assert names and len(names) == len(set(names))
        assert not _FORBIDDEN_EFFECTS & set(names)
        video = names[0] == "dct_perturb"
        assert [name for name in names if name.startswith("audio_")] == list(_AUDIO[case["id"]])
        assert names == (list(_CASCADE) if video else []) + list(_AUDIO[case["id"]])
        if video:
            first_audio = min(
                index for index, name in enumerate(names) if name.startswith("audio_")
            )
            assert first_audio > names.index("brightness")
        else:
            assert not [name for name in names if not name.startswith("audio_")]


def test_case_file_covers_different_audio_sets_and_orders() -> None:
    audio = {
        case["id"]: tuple(name for name in _names(case) if name.startswith("audio_"))
        for case in _cases()
    }
    assert audio["combo-v070-video-all5"] == _STANDARD
    assert audio["combo-v070-video-all5-reordered"] == _REORDERED
    assert audio["combo-v070-audio-all5"] == _STANDARD
    assert audio["combo-v070-video-new3"] == _NEW3
    assert audio["combo-v070-video-modulation-quiet-bed"] == _BC
    assert audio["combo-v070-new3-audio"] == _NEW3
    assert len({frozenset(value) for value in audio.values()}) > 1


def test_video_cascade_matches_the_approved_v060_family_and_bounds() -> None:
    approved = _approved("combo-tune.json", "combo-v060-video-b-weak-c-max")
    for case in _cases():
        if _names(case)[0] != "dct_perturb":
            continue
        current = {name: _params(case, name) for name in _CASCADE}
        assert current == {name: approved[name] for name in _CASCADE}, case["id"]
        assert _params(case, "brightness")["brightness_max"] <= 1.18
        assert _params(case, "rotate") == {"rotate_min": 4.0, "rotate_max": 4.0}
        assert _params(case, "rotation_wobble") == {
            "rotation_wobble_depth_min": 2.0,
            "rotation_wobble_depth_max": 2.0,
        }
        pip = _params(case, "pip_composite")
        assert pip["pip_composite_mode"] == "self_blur"
        assert pip["pip_require_asset"] is False
        assert pip["pip_self_blur_scale_min"] == pip["pip_self_blur_scale_max"] == 0.85
        for key in ("pip_self_blur_zoom_min", "pip_self_blur_zoom_max"):
            assert 1.10 <= pip[key] <= 1.30
        for key in ("pip_self_blur_blur_sigma_min", "pip_self_blur_blur_sigma_max"):
            assert 30.0 <= pip[key] <= 50.0


def test_audio_levers_match_the_approved_v060_strong_and_weak_values() -> None:
    approved = {
        "audio_chorus": (
            AudioChorusParams,
            _approved("audio-chorus.json", "audio-chorus-strong")["audio_chorus"],
        ),
        "audio_flanger": (
            AudioFlangerParams,
            _approved("audio-flanger.json", "audio-flanger-strong")["audio_flanger"],
        ),
        "audio_compression": (
            AudioCompressionParams,
            _approved("audio-compression.json", "audio-compression-strong")["audio_compression"],
        ),
    }
    combo = _approved("combo-tune.json", "combo-v060-video-b-weak-c-max")
    approved["audio_modulation"] = (AudioModulationParams, combo["audio_modulation"])
    approved["audio_quiet_bed"] = (AudioQuietBedParams, combo["audio_quiet_bed"])
    for case in _cases():
        for name in _names(case):
            if name in approved:
                model, params = approved[name]
                model.model_validate(_params(case, name))
                assert _params(case, name) == params, f"{case['id']}:{name}"
    quiet = AudioQuietBedParams.model_validate(_params(_cases()[0], "audio_quiet_bed"))
    assert quiet.audio_quiet_bed_level_min == quiet.audio_quiet_bed_level_max == 0.25
    assert quiet.audio_quiet_bed_probability_max == 1.0


def test_rejected_and_over_bound_audio_params_are_impossible() -> None:
    text = _CASES.read_text(encoding="utf-8")
    for token in ("audio_time_warp", "audio_replace", "audio_noise", "time_warp", "hiss"):
        assert token not in text.lower(), token
    assert '"audio_chorus_probability_max": 1.0' in text
    assert '"audio_compression_channel_skip_max": 0.0' in text
    assert '"pip_require_asset": false' in text
    rejected = (
        (
            AudioQuietBedParams,
            {"audio_quiet_bed_level_min": 0.26, "audio_quiet_bed_level_max": 0.26},
        ),
        (
            AudioModulationParams,
            {"audio_modulation_depth_min": 0.8, "audio_modulation_depth_max": 0.8},
        ),
        (
            AudioModulationParams,
            {"audio_modulation_rate_min": 9.0, "audio_modulation_rate_max": 9.0},
        ),
        (AudioChorusParams, {"audio_chorus_depth_min": 0.8, "audio_chorus_depth_max": 0.8}),
        (AudioChorusParams, {"audio_chorus_mix_min": 0.9, "audio_chorus_mix_max": 0.9}),
        (
            AudioFlangerParams,
            {"audio_flanger_feedback_min": 0.9, "audio_flanger_feedback_max": 0.9},
        ),
        (
            AudioCompressionParams,
            {"audio_compression_ratio_min": 7.0, "audio_compression_ratio_max": 7.0},
        ),
        (
            AudioCompressionParams,
            {"audio_compression_makeup_db_min": 9.0, "audio_compression_makeup_db_max": 9.0},
        ),
    )
    for model, params in rejected:
        with pytest.raises(ValidationError):
            model.model_validate(params)


def test_report_pins_bounds_and_matches_the_cases() -> None:
    report = _report()
    assert report["version"] == "v0.7.0"
    assert report["work_order"] == "combo-tune"
    assert report["case_file"] == "calibration/cases/v0.7.0/combo-tune.json"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["judge_version"] == "2026-12-21.1"
    video = report["approved_bounds"]["video"]
    assert video["cascade"] == "cascade-all-no-edge"
    assert video["excluded_effects"] == ["edge_detect"]
    assert video["effects"] == list(_CASCADE)
    assert video["brightness_max"] == 1.18
    assert video["rotate_max"] == 4.0
    assert video["rotation_wobble_max"] == 2.0
    assert video["self_blur"]["assets"] is False
    audio = report["approved_bounds"]["audio"]
    assert audio["B"]["max_strength"] == "weak"
    assert audio["B"]["upper_compression_ratio"] == 2.5
    assert audio["C"]["audio_quiet_bed_level"] == 0.25
    assert audio["C"]["upper_audio_quiet_bed_level"] == 0.25
    assert audio["chorus"]["params"]["audio_chorus_depth_max"] == 0.6
    assert audio["flanger"]["params"]["audio_flanger_feedback_max"] == 0.5
    assert audio["compression"]["params"]["audio_compression_ratio_max"] == 5.0
    references = report["approved_bounds"]["references"]
    assert "calibration/reports/v0.6.0/summary.json" in references
    assert "calibration/approvals/v0.6.0.json" in references
    cases = {case["id"]: case for case in _cases()}
    rows = {row["case_id"]: row for row in report["cases"]}
    assert list(rows) == list(_CASE_IDS) == list(cases)
    for case_id, case in cases.items():
        row = rows[case_id]
        assert row["kind"] == ("video" if _names(case)[0] == "dct_perturb" else "audio")
        assert row["effects"] == _names(case)
        assert row["params"] == {effect["name"]: effect["params"] for effect in case["effects"]}


def test_report_matrix_counts_and_candidates_are_consistent() -> None:
    report = _report()
    for row in report["cases"]:
        entries = row["matrix"]
        assert [entry["video_id"] for entry in entries] == list(_TUNE)
        assert row["comparisons"] == len(_TUNE) == 8
        passed = sum(entry["status"] == "passed" for entry in entries)
        failed = sum(entry["status"] == "failed" for entry in entries)
        skipped = sum(entry["status"] not in {"passed", "failed"} for entry in entries)
        assert row["passed"] == passed and row["failed"] == failed
        assert passed + failed + skipped == row["comparisons"]
        codes = Counter(code for entry in entries for code in entry["failure_codes"])
        for entry in entries:
            assert set(entry["failure_codes"]) <= _CODES
            assert entry["category"] == entry["video_id"].split("/", 1)[0]
            video, audio = _broken(entry)
            assert entry["video_broken"] == video
            assert entry["audio_broken"] == audio
            assert entry["both_broken"] == (video and audio)
        assert row["failure_codes"] == {code: codes[code] for code in _CODES}
        assert row["video_fingerprint_count"] == codes["video_fingerprint_match"]
        assert row["audio_fingerprint_count"] == codes["audio_fingerprint_match"]
        assert row["video_broken"] == sum(entry["video_broken"] for entry in entries)
        assert row["audio_broken"] == sum(entry["audio_broken"] for entry in entries)
        assert row["both_broken"] == sum(entry["both_broken"] for entry in entries)
        assert row["video_candidate"] == (row["video_broken"] > 0)
        assert row["audio_candidate"] == (row["audio_broken"] > 0)
        assert row["both_candidate"] == (row["both_broken"] > 0)
    rows = report["cases"]
    totals = report["totals"]
    assert totals["comparisons"] == 48
    assert totals["passed"] == report["passed"] == sum(row["passed"] for row in rows)
    assert totals["failed"] == report["failed"] == sum(row["failed"] for row in rows)
    assert totals["passed"] + totals["failed"] + totals["skipped"] == totals["comparisons"]
    assert totals["unverified"] == totals["judge_errors"] == totals["render_errors"] == 0
    assert totals["both_broken"] == sum(row["both_broken"] for row in rows)
    assert totals["failure_codes"] == {
        code: sum(row["failure_codes"][code] for row in rows) for code in _CODES
    }
    assert report["aggregates"]["failure_codes"] == totals["failure_codes"]
    assert report["both_fingerprints_broken"] == (totals["both_broken"] > 0 or totals["passed"] > 0)
    assert report["status"] in {"completed", "no_pass"}
    assert report["status"] != "needs-decision"
    assert report["judge"]["command"] == "uv run --directory $CONTENT_ID_DIR --no-sync content-id"


def test_report_size_format_qc_and_audio_application_are_valid() -> None:
    report = _report()
    size = report["size"]
    assert size["max_output_bytes"] == _MAX_BYTES
    assert size["source"] == "default"
    assert size["review_clip"] == "voice/53_02_04"
    assert size["review_clip_source_bytes"] == _SOURCE_BYTES
    assert size["review_clip_limit_bytes"] == _LIMIT_BYTES
    assert len(size["videos"]) == 48
    for row in size["videos"]:
        assert row["limit_bytes"] == min(_MAX_BYTES, 2 * row["source_bytes"])
        assert row["actual_bytes"] < row["limit_bytes"]
        assert row["cap_hit"] == (row["actual_bytes"] * 100 >= 95 * row["limit_bytes"])
    assert size["max_actual_bytes"] == max(row["actual_bytes"] for row in size["videos"])
    assert size["cap_hit_count"] == sum(row["cap_hit"] for row in size["videos"])
    assert size["status"] == "strictly_below_limit"
    assert report["format"] == {
        "width": 1080,
        "height": 1920,
        "aspect": "9:16",
        "passed": 48,
        "failed": 0,
    }
    assert report["qc"]["runs"] == report["qc"]["passed"] == 48
    assert report["qc"]["failed"] == 0
    assert report["qc"]["integrity_only"] is True
    assert report["totals"]["qc_passed"] == 48
    case_effects = Counter(name for case in _cases() for name in _names(case))
    expected = {
        name: count * 8 for name, count in case_effects.items() if name.startswith("audio_")
    }
    application = report["audio_application"]
    assert application["renders"] == 48
    assert application["applied"] == expected
    assert "probability_skip" not in application["skips"]
    assert "channel_skip" not in application["skips"]


def test_reports_stay_compact_and_free_of_forbidden_tokens() -> None:
    assert _REPORT_JSON.stat().st_size < 200 * 1024
    assert _REPORT_MD.stat().st_size < 100 * 1024
    for path in (_CASES, _REPORT_JSON, _REPORT_MD):
        assert not _forbidden_hits(path.read_text(encoding="utf-8")), path.name
    markdown = _REPORT_MD.read_text(encoding="utf-8")
    assert "6×8" in markdown or "6x8" in markdown
    assert "does not block admission or release" in markdown
    assert "both_fingerprints_broken" in markdown
