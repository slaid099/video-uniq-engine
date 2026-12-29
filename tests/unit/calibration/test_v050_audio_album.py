"""Committed v0.5.0 audio album case, report and no-candidate invariants."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases
from video_uniq_engine.schemas.effect.audio_params import AudioTimeWarpParams

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.5.0" / "audio-album.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.5.0"
_PROBE_REPORT = _REPORTS / "probe-audio.json"
_MANIFEST = _ROOT / "calibration" / "corpus" / "manifest.json"
_FROZEN_V040 = _ROOT / "calibration" / "reports" / "v0.4.0" / "summary.json"

_CASE_ID = "album-audio-time-warp-max"
_REVIEW_CLIP = "voice/53_02_04"
_SOURCE_BYTES = 3_782_355
_MAX_BYTES = 50_000_000
_LIMIT_BYTES = 7_564_710
_ACTUAL_BYTES = 3_641_390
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


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _report() -> dict[str, Any]:
    return _load(_REPORTS / "audio-album.json")


def _case() -> dict[str, Any]:
    return _load(_CASES)["cases"][0]


def _params() -> dict[str, Any]:
    return _case()["effects"][0]["params"]


def _tune_ids() -> list[str]:
    entries = _load(_MANIFEST)["entries"]
    return [entry["id"] for entry in entries if entry["split"] == "tune"]


def test_one_max_case_uses_existing_time_warp() -> None:
    """Exactly one tune case at the schema maximum of the existing effect."""
    document = _load(_CASES)
    cases = load_cases(_CASES)
    assert [case.id for case in cases] == [_CASE_ID]
    assert len(document["cases"]) == 1
    assert cases[0].attempts == (0,)
    assert [effect["name"] for effect in document["cases"][0]["effects"]] == ["audio_time_warp"]
    params = _params()
    model = AudioTimeWarpParams(**params)
    assert model.audio_time_warp_enabled is True
    assert model.audio_time_warp_probability_min == 1.0
    assert model.audio_time_warp_probability_max == 1.0
    assert model.audio_time_warp_strength_min == 1.0
    assert model.audio_time_warp_strength_max == 1.0
    assert model.audio_time_warp_strength_min == model.audio_time_warp_strength_max
    text = _CASES.read_text(encoding="utf-8").lower()
    for effect in _FORBIDDEN_EFFECTS:
        assert effect not in text
    for token in ("/home/", "/tmp/", "base64", ".mp4", "asset"):
        assert token not in text
    for old in ("0.25", "0.5", "0.8", "weak", "medium", "strong"):
        assert old not in text


def test_lever_and_single_max_value() -> None:
    """The report mirrors the case and records one applied max-strength value."""
    report = _report()
    lever = report["lever"]
    assert report["version"] == "v0.5.0"
    assert report["work_order"] == "audio-album"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["review_clip"] == _REVIEW_CLIP
    assert report["case_file"] == "calibration/cases/v0.5.0/audio-album.json"
    assert lever["kind"] == lever["effect"] == "audio_time_warp"
    assert lever["slot"] == "audio"
    assert lever["case_ids"] == [_CASE_ID]
    assert lever["strength"] == lever["max_strength"] == 1.0
    assert lever["ladder_parameter"] == "audio_time_warp_strength"
    assert lever["selection_reason"].startswith("probe-audio.json has no audio_candidate")
    values = report["values"]
    assert len(values) == 1
    value = values[0]
    assert value["label"] == "max"
    assert value["case_id"] == _CASE_ID
    assert value["effects"] == ["audio_time_warp"]
    assert value["params"] == _params()
    assert value["strength"] == 1.0
    assert value["runs"] == value["successes"] == 8
    assert value["failures"] == 0
    applied = value["applied"]
    assert applied["runs"] == applied["applied"] == 8
    assert applied["skipped"] == 0
    assert applied["skip_codes"] == []
    assert applied["resolved"]["probability"] == 1.0
    assert applied["resolved"]["strength"] == 1.0
    assert applied["resolved"]["window_s"] == 0.2
    assert applied["resolved"]["segments"] == 26
    assert len(value["seeds"]) == 8
    assert value["seed"] == value["seeds"][_REVIEW_CLIP]
    assert set(applied["resolved_by_video"]) == set(_tune_ids())
    for run in applied["resolved_by_video"].values():
        assert run["applied"] is True
        assert run["probability"] == run["strength"] == 1.0
        assert run["window_s"] == 0.2
        assert run["segments"] == 26


def test_probe_counts_and_matrix_are_honest() -> None:
    """The tune measure has 8 valid comparisons and no audio break anywhere."""
    report = _report()
    probe = report["probe"]
    assert probe["judge_version"] == "2026-12-21.1"
    assert probe["comparisons"] == 8
    assert probe["passed"] == 0 and probe["failed"] == 8
    assert probe["unverified"] == probe["judge_errors"] == probe["render_errors"] == 0
    assert probe["qc_passed"] == 8
    assert probe["audio_broken"] == probe["video_broken"] == probe["both_broken"] == 0
    assert probe["failure_codes"] == {
        "video_fingerprint_match": 8,
        "audio_fingerprint_match": 8,
    }
    assert probe["applied"] == {_CASE_ID: 8}
    assert probe["skipped"] == {_CASE_ID: 0}
    assert probe["skip_codes"] == {}
    assert probe["candidate"] is False
    assert len(probe["by_value"]) == 1
    summary = probe["by_value"][0]
    assert summary["comparisons"] == summary["failed"] == 8
    assert summary["passed"] == summary["audio_broken"] == 0
    matrix = probe["matrix"]
    assert [row["video_id"] for row in matrix] == _tune_ids()
    for row in matrix:
        assert row["status"] == "failed"
        assert row["passed"] is False
        assert set(row["failure_codes"]) <= {
            "video_fingerprint_match",
            "audio_fingerprint_match",
        }
        assert row["audio_broken"] is False
        assert row["video_broken"] is False
        assert row["both_broken"] is False
        assert row["output_bytes"] < row["limit_bytes"]
        assert row["limit_bytes"] == min(_MAX_BYTES, 2 * row["source_bytes"])
        assert row["cap_hit"] is False


def test_precheck_format_audio_and_video_unchanged() -> None:
    """The review render keeps geometry, timing and its audio stream."""
    precheck = _report()["precheck"]
    assert precheck["review_clip"] == _REVIEW_CLIP
    assert precheck["format"] == "1080x1920"
    assert precheck["aspect"] == "9:16"
    assert precheck["fps"] == 24.0
    assert precheck["video_frames"] == 124
    assert precheck["duration_s"] == 5.166667
    assert precheck["video_unchanged"] is True
    assert "identity [0:v:0]null[vout]" in precheck["video_basis"]
    stream = precheck["audio_stream"]
    assert (stream["codec"], stream["sample_rate"], stream["channels"]) == ("aac", 32000, 2)
    assert stream["layout"] == "stereo"
    assert stream["expected_match"] is True
    level = precheck["audio_level"]
    assert level["status"] == "pass"
    assert level["silence"] is False
    assert level["clipping"] is False
    assert level["integrated_lufs"] < 0
    assert precheck["speech_audible"] is None
    assert precheck["speech_audible_basis"].startswith("not assessed automatically")
    assert precheck["no_noise"] is True
    assert precheck["no_replace"] is True
    assert precheck["qc_integrity"] == "passed"
    frames = precheck["extracted_frames"]
    assert frames["count"] == 3
    assert frames["format"] == "1080x1920"
    assert frames["sent"] is frames["committed"] is False
    assert frames["removed"] is True


def test_size_gate_is_strict_for_the_review_clip() -> None:
    """The review clip stays strictly below L=min(M,2*S) with no cap hit."""
    size = _report()["size"]
    assert size["source_bytes"] == _SOURCE_BYTES
    assert size["max_output_bytes"] == _MAX_BYTES
    assert size["limit_bytes"] == min(_MAX_BYTES, 2 * _SOURCE_BYTES) == _LIMIT_BYTES
    assert size["source"] == "source"
    actual = size["actual_bytes"]
    assert actual == _ACTUAL_BYTES < _LIMIT_BYTES
    assert actual < _MAX_BYTES
    assert size["ratio_to_source"] == round(actual / _SOURCE_BYTES, 6)
    assert size["ratio_to_limit"] == round(actual / _LIMIT_BYTES, 6)
    assert size["cap_hit"] is False
    assert size["status"] == "passed"


def test_no_candidate_has_no_album_and_no_verdict() -> None:
    """No audio candidate means no shown album and no invented verdict."""
    report = _report()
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
    assert report["decision"].startswith("The max-strength audio_time_warp")


def test_previous_probe_facts_are_preserved() -> None:
    """The earlier 0.25/0.50/0.80 probe stays history and not a candidate."""
    previous = _report()["previous_probe"]
    assert previous["issue"] == 116
    assert previous["strengths"] == [0.25, 0.5, 0.8]
    assert previous["comparisons"] == 24
    assert previous["passed"] == 0
    assert previous["failed"] == 24
    assert previous["audio_broken"] == 0
    assert previous["video_broken"] == 0
    assert previous["both_broken"] == 0
    assert previous["failure_codes"] == {
        "audio_fingerprint_match": 24,
        "video_fingerprint_match": 24,
    }
    assert previous["album"] == {"sent": False, "message_id": None}
    assert previous["verdict"] is None
    assert previous["candidate"] is False
    assert previous["status"] == "no_candidate"


def test_external_commands_frozen_state_and_compact_files() -> None:
    """Placeholders only, v0.4.0 still rejected and every file is compact."""
    report = _report()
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
