"""Committed v0.5.0 audio album case, report and no-candidate invariants."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.5.0" / "audio-album.json"
_PROBE_REPORT = _ROOT / "calibration" / "reports" / "v0.5.0" / "probe-audio.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.5.0"
_MANIFEST = _ROOT / "calibration" / "corpus" / "manifest.json"
_FROZEN_V040 = _ROOT / "calibration" / "reports" / "v0.4.0" / "summary.json"

_LABELS = ("weak", "medium", "strong")
_STRENGTHS = {"weak": 0.25, "medium": 0.5, "strong": 0.8}
_REVIEW_CLIP = "voice/53_02_04"
_SOURCE_BYTES = 3_782_355
_MAX_BYTES = 50_000_000
_LIMIT_BYTES = 7_564_710
_FORBIDDEN_EFFECTS = ("audio_replace", "audio_noise")
_STATUSES = {"ready", "awaiting_verdict", "verdict_received", "no_candidate"}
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
_REQUIRED_QC = ("black_frames", "freeze", "flicker", "crop", "uniform_frames", "audio_level")


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_id(label: str) -> str:
    return f"album-audio-audio_time_warp-{label}"


def _album_cases() -> dict[str, dict[str, Any]]:
    return {case["id"]: case for case in _load(_CASES)["cases"]}


def _params(case: dict[str, Any]) -> dict[str, Any]:
    return case["effects"][0]["params"]


def _tune_ids() -> list[str]:
    entries = _load(_MANIFEST)["entries"]
    return [entry["id"] for entry in entries if entry["split"] == "tune"]


def test_three_values_are_one_time_warp_ladder() -> None:
    """Exactly three cases, one lever, one review clip and a rising ladder."""
    document = _load(_CASES)
    cases = load_cases(_CASES)
    ids = [case.id for case in cases]
    assert ids == [_case_id(label) for label in _LABELS]
    assert len(ids) == len(set(ids)) == 3
    assert all(case.attempts == (0,) for case in cases)
    assert len(document["cases"]) == 3
    for label, case in zip(_LABELS, document["cases"], strict=True):
        assert [effect["name"] for effect in case["effects"]] == ["audio_time_warp"]
        params = _params(case)
        assert params["audio_time_warp_enabled"] is True
        assert params["audio_time_warp_probability_min"] == 1.0
        assert params["audio_time_warp_probability_max"] == 1.0
        strength = params["audio_time_warp_strength_min"]
        assert strength == params["audio_time_warp_strength_max"] == _STRENGTHS[label]
        assert 0.0 < strength <= 1.0
    strengths = [_STRENGTHS[label] for label in _LABELS]
    assert strengths == sorted(set(strengths))
    text = _CASES.read_text(encoding="utf-8").lower()
    for effect in _FORBIDDEN_EFFECTS:
        assert effect not in text
    for token in ("/home/", "/tmp/", "base64", ".mp4", "asset"):
        assert token not in text


def test_lever_comes_from_probe_without_audio_candidate() -> None:
    """The probe has no audio candidate, so R14 selects the clean new effect."""
    probe = _load(_PROBE_REPORT)
    assert probe["candidates"]["audio_candidate"] == 0
    assert probe["outcome"] == "no_candidate"
    report = _load(_REPORTS / "audio-album.json")
    lever = report["lever"]
    assert report["source_probe"] == "calibration/reports/v0.5.0/probe-audio.json"
    assert lever["kind"] == "audio_time_warp"
    assert lever["effect"] == "audio_time_warp"
    assert lever["slot"] == "audio"
    assert lever["case_ids"] == [_case_id(label) for label in _LABELS]
    assert lever["ladder_parameter"] == "audio_time_warp_strength"
    assert lever["selection_reason"].startswith("probe-audio.json has no audio_candidate")
    assert lever["fixed_params"]["audio_time_warp_probability_min"] == 1.0


def test_report_values_match_cases_and_applied_runs() -> None:
    """Three values mirror the cases and every tune render applied the effect."""
    report = _load(_REPORTS / "audio-album.json")
    cases = _album_cases()
    values = report["values"]
    assert [value["label"] for value in values] == list(_LABELS)
    assert len(values) == 3
    for value in values:
        case = cases[value["case_id"]]
        assert value["case_id"] == _case_id(value["label"])
        assert value["effects"] == ["audio_time_warp"]
        assert value["params"] == _params(case)
        assert value["strength"] == _STRENGTHS[value["label"]]
        assert value["ladder"] == {
            "parameter": "audio_time_warp_strength",
            "value": _STRENGTHS[value["label"]],
        }
        applied = value["applied"]
        assert applied["runs"] == applied["applied"] == 8
        assert applied["skipped"] == 0
        assert applied["skip_codes"] == []
        assert applied["resolved"]["probability"] == 1.0
        assert applied["resolved"]["strength"] == _STRENGTHS[value["label"]]
        assert 0.0 < applied["resolved"]["window_s"] <= 0.5
        assert applied["resolved"]["segments"] >= 2
        assert 1 <= applied["resolved"]["swaps_min"] <= applied["resolved"]["swaps_max"]
        assert value["runs"] == value["successes"] == 8
        assert value["failures"] == 0
        assert len(value["seeds"]) == 8
        assert value["seed"] == value["seeds"][_REVIEW_CLIP]


def test_probe_counts_and_matrix_are_honest() -> None:
    """The tune measure has 24 valid comparisons and no audio break anywhere."""
    report = _load(_REPORTS / "audio-album.json")
    probe = report["probe"]
    assert report["version"] == "v0.5.0"
    assert report["work_order"] == "audio-album"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["review_clip"] == _REVIEW_CLIP
    assert report["case_file"] == "calibration/cases/v0.5.0/audio-album.json"
    assert probe["judge_version"] == "2026-12-21.1"
    assert probe["comparisons"] == 24
    assert probe["passed"] == 0 and probe["failed"] == 24
    assert probe["unverified"] == probe["judge_errors"] == probe["render_errors"] == 0
    assert probe["qc_passed"] == 24
    assert probe["audio_broken"] == probe["video_broken"] == probe["both_broken"] == 0
    assert probe["failure_codes"] == {
        "video_fingerprint_match": 24,
        "audio_fingerprint_match": 24,
    }
    assert set(probe["applied"].values()) == {8}
    assert set(probe["skipped"].values()) == {0}
    assert probe["skip_codes"] == {}
    assert probe["candidate"] is False
    matrix = probe["matrix"]
    assert [row["video_id"] for row in matrix] == _tune_ids()
    for row in matrix:
        assert set(row["values"]) == set(_LABELS)
        for cell in row["values"].values():
            assert cell["status"] == "failed"
            assert cell["passed"] is False
            assert set(cell["failure_codes"]) <= {
                "video_fingerprint_match",
                "audio_fingerprint_match",
            }
            assert cell["audio_broken"] is False
            assert cell["video_broken"] is False
            assert cell["both_broken"] is False
    for summary in probe["by_value"]:
        assert summary["comparisons"] == summary["failed"] == 8
        assert summary["passed"] == 0
        assert summary["audio_broken"] == 0
        assert summary["failure_codes"]["audio_fingerprint_match"] == 8


def test_precheck_format_audio_and_video_unchanged() -> None:
    """Every review render keeps 1080x1920, its audio stream and identity video."""
    report = _load(_REPORTS / "audio-album.json")
    precheck = report["precheck"]
    assert precheck["review_clip"] == _REVIEW_CLIP
    assert precheck["format"] == "1080x1920"
    assert precheck["aspect"] == "9:16"
    assert precheck["fps"] == 24.0
    assert precheck["video_unchanged"] is True
    stream = precheck["audio_stream"]
    assert stream["codec"] == "aac"
    assert (stream["sample_rate"], stream["channels"], stream["layout"]) == (
        32000,
        2,
        "stereo",
    )
    assert stream["expected_match"] is True
    assert precheck["audio_level"]["status"] == "pass"
    assert precheck["audio_level"]["silence"] is False
    assert precheck["qc_integrity"] == "passed 3/3"
    assert precheck["frames"] == {
        "extracted_per_value": 3,
        "purpose": "technical check only",
        "sent": False,
        "committed": False,
    }
    assert precheck["rejected"] == []
    assert [value["label"] for value in precheck["values"]] == list(_LABELS)
    for value in precheck["values"]:
        assert value["case_id"] == _case_id(value["label"])
        assert value["frame_format"] == "1080x1920"
        assert value["aspect"] == "9:16"
        assert value["fps"] == 24.0
        assert value["duration_s"] > 0
        assert value["frames"] == 3
        assert value["audio_stream"]["expected_match"] is True
        assert value["audio_level"]["status"] == "pass"
        assert value["video_unchanged"] is True
        assert value["qc_integrity"] == "passed"


def test_size_gate_is_strict_for_every_value() -> None:
    """The review clip stays strictly below L=min(M,2*S) with no cap hit."""
    report = _load(_REPORTS / "audio-album.json")
    size = report["size"]
    assert size["source_bytes"] == _SOURCE_BYTES
    assert size["max_output_bytes"] == _MAX_BYTES
    assert size["limit_bytes"] == min(_MAX_BYTES, 2 * _SOURCE_BYTES) == _LIMIT_BYTES
    assert size["all_below_limit"] is True
    assert [value["label"] for value in size["values"]] == list(_LABELS)
    for value in size["values"]:
        assert value["case_id"] == _case_id(value["label"])
        actual = value["actual_bytes"]
        assert actual < _LIMIT_BYTES
        assert actual < _MAX_BYTES
        assert value["status"] == "passed"
        assert value["ratio_to_source"] == round(actual / _SOURCE_BYTES, 6)
        assert value["ratio_to_limit"] == round(actual / _LIMIT_BYTES, 6)
        assert value["cap_hit"] is (actual * 100 >= 95 * _LIMIT_BYTES)


def test_album_and_verdict_are_not_invented() -> None:
    """No candidate means no shown album, no sent message and no verdict."""
    report = _load(_REPORTS / "audio-album.json")
    album = report["album"]
    assert album["sent"] is False
    assert album["message_id"] is None
    assert album["message_ids"] == []
    assert album["files"] == []
    assert album["batches"] == []
    assert album["captions"] == []
    assert album["reason"].startswith("R15 no_candidate")
    verdict = report["verdict"]
    assert verdict["verdict"] is None
    assert verdict["quote"] is None
    assert verdict["date"] is None
    assert verdict["album_message_id"] is None
    assert verdict["interpretation"] == "no_candidate_no_album"
    assert verdict["accepted"] is None
    assert verdict["upper_bound"] is None
    assert verdict["rejected"] is False
    assert verdict["shown_before_reject"] is False
    assert report["rejected_effects"] == []
    assert report["status"] == "no_candidate"
    assert report["status"] in _STATUSES
    assert report["needs_decision"] is True
    assert report["decision"].startswith("The audio_time_warp lever did not break")


def test_external_commands_frozen_state_and_compact_files() -> None:
    """Placeholders only, v0.4.0 still rejected and every file is compact."""
    report = _load(_REPORTS / "audio-album.json")
    for value in report["external"].values():
        assert isinstance(value, str) and value.startswith("$")
    assert len(report["rerun_commands"]) == 2
    sweep, baseline = report["rerun_commands"]
    assert "$OUT_SWEEP" in sweep and "$CORPUS_DIR" in sweep
    assert "calibration/cases/v0.5.0/audio-album.json" in sweep
    assert "--split tune" in sweep and "--no-contact-sheets" in sweep
    assert "--video-id" not in sweep
    assert "$OUT_BASELINE" in baseline and "$OUT_SWEEP" in baseline
    assert "--renders-dir" in baseline and "--copies 1" in baseline
    assert "$CONTENT_ID_DIR" in baseline
    assert _load(_FROZEN_V040)["status"] == "rejected"
    assert not (_ROOT / "calibration" / "approvals" / "v0.4.0.json").exists()
    assert (_ROOT / "calibration" / "approvals" / "v0.3.0.json").is_file()
    assert (_REPORTS / "audio-album.json").stat().st_size < 200 * 1024
    assert (_REPORTS / "audio-album.md").stat().st_size < 100 * 1024
    paths = (_CASES, _REPORTS / "audio-album.json", _REPORTS / "audio-album.md")
    for path in paths:
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"
