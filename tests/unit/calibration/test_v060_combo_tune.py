"""Committed v0.6.0 combo-tune case and report invariants.

Reads only committed JSON and Markdown: no FFmpeg, corpus, network or judge.
Checks the approved v0.5.0 lever bounds, engine pre-pass rules and the honest
judge result, including the non-blocking ``both_fingerprints_broken=false``
and ``passed=0`` case.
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
    AudioModulationParams,
    AudioQuietBedParams,
)

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.6.0" / "combo-tune.json"
_ALBUM = _ROOT / "calibration" / "cases" / "v0.5.0" / "video-album.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.6.0"
_REPORT_JSON = _REPORTS / "combo-tune.json"
_REPORT_MD = _REPORTS / "combo-tune.md"
_CASE_IDS = (
    "combo-v060-video-b-weak-c-max",
    "combo-v060-video-b-weak",
    "combo-v060-video-c-max",
    "combo-v060-audio-b-weak-c-max",
    "combo-v060-video-only",
)
_AUDIO = {
    "combo-v060-video-b-weak-c-max": ("audio_modulation", "audio_quiet_bed"),
    "combo-v060-video-b-weak": ("audio_modulation",),
    "combo-v060-video-c-max": ("audio_quiet_bed",),
    "combo-v060-audio-b-weak-c-max": ("audio_modulation", "audio_quiet_bed"),
    "combo-v060-video-only": (),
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
_SOURCE_BYTES = 3_782_355
_MAX_BYTES = 50_000_000
_LIMIT_BYTES = 7_564_710
_B_VALUES = (0.2, 0.2, 4.0, 4.0, 0.1, 0.15, 2.5)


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


def _approved() -> dict[str, dict[str, Any]]:
    album = _load(_ALBUM)["cases"]
    cascade = next(case for case in album if case["id"] == "video-album-cascade-all-no-edge")
    params = {effect["name"]: effect["params"] for effect in cascade["effects"]}
    brightness = next(case for case in album if case["id"] == "video-album-brightness-1-18")
    params["brightness"] = brightness["effects"][0]["params"]
    return params


def _broken(entry: dict[str, Any]) -> tuple[bool, bool]:
    codes = entry["failure_codes"]
    passed = entry["status"] == "passed"
    video = passed or "video_fingerprint_match" not in codes
    audio = passed or "audio_fingerprint_match" not in codes
    return video, audio


def test_case_file_has_five_combo_cases_with_one_first_prepass() -> None:
    raw = _cases()
    assert [case["id"] for case in raw] == list(_CASE_IDS)
    loaded = load_cases(_CASES)
    assert [case.id for case in loaded] == list(_CASE_IDS)
    assert all(case.attempts == (0,) for case in loaded)
    assert len({case.id for case in loaded}) == 5
    for case in raw:
        names = _names(case)
        assert case["attempts"] == [0]
        assert names and len(names) == len(set(names))
        assert not _FORBIDDEN_EFFECTS & set(names)
        video = "dct_perturb" in names
        assert [n for n in names if n in {"dct_perturb", "micro_cuts"}] == (
            ["dct_perturb"] if video else []
        )
        expected = (list(_CASCADE) if video else []) + list(_AUDIO[case["id"]])
        assert names == expected


def test_video_cascade_matches_approved_family_and_bounds() -> None:
    approved = _approved()
    assert list(approved) == list(_CASCADE)
    for case in _cases():
        if "dct_perturb" not in _names(case):
            continue
        current = {name: _params(case, name) for name in _CASCADE}
        assert current == approved, case["id"]
        assert _params(case, "brightness") == {"brightness_min": 1.18, "brightness_max": 1.18}
        assert _params(case, "rotate") == {"rotate_min": 4.0, "rotate_max": 4.0}
        assert _params(case, "rotation_wobble") == {
            "rotation_wobble_depth_min": 2.0,
            "rotation_wobble_depth_max": 2.0,
        }
        pip = _params(case, "pip_composite")
        assert pip == {
            "pip_composite_mode": "self_blur",
            "pip_require_asset": False,
            "pip_skip_min": 0.0,
            "pip_skip_max": 0.0,
            "pip_self_blur_zoom_min": 1.3,
            "pip_self_blur_zoom_max": 1.3,
            "pip_self_blur_blur_sigma_min": 50.0,
            "pip_self_blur_blur_sigma_max": 50.0,
            "pip_self_blur_scale_min": 0.85,
            "pip_self_blur_scale_max": 0.85,
        }


def test_audio_levers_stay_on_weak_b_and_max_c() -> None:
    for case in _cases():
        names = _names(case)
        if "audio_modulation" in names:
            param = AudioModulationParams.model_validate(_params(case, "audio_modulation"))
            values = (
                param.audio_modulation_depth_min,
                param.audio_modulation_depth_max,
                param.audio_modulation_rate_min,
                param.audio_modulation_rate_max,
                param.audio_modulation_echo_decay_max,
                param.audio_modulation_reverb_room_max,
                param.audio_modulation_compression_ratio_max,
            )
            assert values == _B_VALUES
            assert param.audio_modulation_enabled is True
            assert param.audio_modulation_probability_min == 1.0
            assert param.audio_modulation_probability_max == 1.0
            assert param.audio_modulation_channel_skip_min == 0.0
            assert param.audio_modulation_channel_skip_max == 0.0
        if "audio_quiet_bed" in names:
            quiet = AudioQuietBedParams.model_validate(_params(case, "audio_quiet_bed"))
            assert quiet.audio_quiet_bed_enabled is True
            assert quiet.audio_quiet_bed_probability_min == 1.0
            assert quiet.audio_quiet_bed_probability_max == 1.0
            assert quiet.audio_quiet_bed_level_min == 0.25
            assert quiet.audio_quiet_bed_level_max == 0.25


def test_case_file_has_no_rejected_assets_paths_or_out_of_bound_params() -> None:
    text = _CASES.read_text(encoding="utf-8").lower()
    for token in (
        *_FORBIDDEN_TOKENS,
        "audio_replace",
        "audio_noise",
        "time_warp",
        "pip_dir",
        "overlay",
    ):
        assert token not in text, token
    assert '"pip_require_asset": false' in text
    assert '"pip_composite_mode": "self_blur"' in text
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
            {
                "audio_modulation_compression_ratio_min": 7.0,
                "audio_modulation_compression_ratio_max": 7.0,
            },
        ),
    )
    for model, params in rejected:
        with pytest.raises(ValidationError):
            model.model_validate(params)


def test_report_pins_bounds_and_matches_the_cases() -> None:
    report = _report()
    assert report["version"] == "v0.6.0"
    assert report["work_order"] == "combo-tune"
    assert report["case_file"] == "calibration/cases/v0.6.0/combo-tune.json"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["copies"] == 1
    assert report["judge_version"] == "2026-12-21.1"
    video = report["approved_bounds"]["video"]
    assert video["cascade"] == "cascade-all-no-edge"
    assert video["brightness_max"] == 1.18
    assert video["rotate_max"] == 4.0
    assert video["rotation_wobble_max"] == 2.0
    assert video["self_blur"] == {
        "scale": 0.85,
        "zoom_min": 1.1,
        "zoom_max": 1.3,
        "blur_min": 30.0,
        "blur_max": 50.0,
        "assets": False,
    }
    assert "edge_detect" in video["excluded_effects"]
    audio = report["approved_bounds"]["audio"]
    assert audio["B"] == {
        "effect": "audio_modulation",
        "max_strength": "weak",
        "depth": 0.2,
        "rate_hz": 4.0,
        "echo_decay": 0.1,
        "reverb_room": 0.15,
        "compression_ratio": 2.5,
        "upper_compression_ratio": 2.5,
    }
    assert audio["C"] == {
        "effect": "audio_quiet_bed",
        "audio_quiet_bed_level": 0.25,
        "mix_percent": 25.0,
        "upper_audio_quiet_bed_level": 0.25,
    }
    references = report["approved_bounds"]["references"]
    assert "calibration/reports/v0.5.0/summary.json" in references
    assert "calibration/approvals/v0.5.0.json" in references
    cases = {case["id"]: case for case in _cases()}
    rows = {row["case_id"]: row for row in report["cases"]}
    assert list(rows) == list(_CASE_IDS) == list(cases)
    for case_id, case in cases.items():
        row = rows[case_id]
        assert row["kind"] == ("audio" if case_id == "combo-v060-audio-b-weak-c-max" else "video")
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
        skipped = sum(entry["status"] == "skipped" for entry in entries)
        assert row["passed"] == passed
        assert row["failed"] == failed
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
    assert totals["comparisons"] == 40
    assert totals["passed"] == report["passed"] == sum(row["passed"] for row in rows) == 0
    assert totals["failed"] == report["failed"] == sum(row["failed"] for row in rows)
    assert totals["passed"] + totals["failed"] + totals["skipped"] == totals["comparisons"]
    assert totals["unverified"] == totals["judge_errors"] == totals["render_errors"] == 0
    assert totals["video_broken"] == sum(row["video_broken"] for row in rows)
    assert totals["audio_broken"] == sum(row["audio_broken"] for row in rows)
    assert totals["both_broken"] == sum(row["both_broken"] for row in rows)
    assert totals["failure_codes"] == {
        code: sum(row["failure_codes"][code] for row in rows) for code in _CODES
    }
    assert report["aggregates"]["failure_codes"] == totals["failure_codes"]
    assert report["both_fingerprints_broken"] == (totals["both_broken"] > 0 or totals["passed"] > 0)
    assert report["status"] in {"completed", "no_pass"}
    command = report["judge"]["command"]
    assert command == "uv run --directory $CONTENT_ID_DIR --no-sync content-id"


def test_report_size_format_qc_and_audio_application_are_valid() -> None:
    report = _report()
    size = report["size"]
    assert size["max_output_bytes"] == _MAX_BYTES
    assert size["source"] == "default"
    assert size["review_clip"] == "voice/53_02_04"
    assert size["review_clip_source_bytes"] == _SOURCE_BYTES
    assert size["review_clip_limit_bytes"] == _LIMIT_BYTES
    assert len(size["videos"]) == 40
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
        "passed": 40,
        "failed": 0,
    }
    assert report["qc"]["runs"] == report["qc"]["passed"] == 40
    assert report["qc"]["failed"] == 0
    assert report["qc"]["integrity_only"] is True
    assert "frame_size" in report["qc"]["checks"]
    assert "audio_level" in report["qc"]["checks"]
    assert report["totals"]["qc_passed"] == 40
    assert report["totals"]["qc_failed"] == 0
    application = report["audio_application"]
    assert application["renders"] == 40
    assert application["applied"] == {"audio_modulation": 24, "audio_quiet_bed": 24}
    assert "probability_skip" not in application["skips"]
    assert "channel_skip" not in application["skips"]


def test_reports_stay_compact_and_free_of_forbidden_tokens() -> None:
    assert _REPORT_JSON.stat().st_size < 200 * 1024
    assert _REPORT_MD.stat().st_size < 100 * 1024
    for path in (_CASES, _REPORT_JSON, _REPORT_MD):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"
    markdown = _REPORT_MD.read_text(encoding="utf-8")
    assert "5×8" in markdown or "5x8" in markdown
    assert "does not block admission or release" in markdown
    assert "both_fingerprints_broken" in markdown
