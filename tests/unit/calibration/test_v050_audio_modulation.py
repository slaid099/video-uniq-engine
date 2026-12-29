"""Committed v0.5.0 audio-modulation case and report invariants."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from video_uniq_engine.calibration.cases import load_cases
from video_uniq_engine.schemas.calibration.models import CalibrationCases
from video_uniq_engine.schemas.effect.audio_params import AudioModulationParams

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.5.0" / "audio-modulation.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.5.0"
_ALLOWED_CODES = {"video_fingerprint_match", "audio_fingerprint_match"}
_FORBIDDEN_EFFECTS = {"audio_replace", "audio_noise"}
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
_LABELS = {
    "audio-modulation-weak": "weak",
    "audio-modulation-medium": "medium",
    "audio-modulation-strong": "strong",
}
_STRENGTH = ("depth", "rate", "echo_decay", "reverb_room", "compression_ratio")


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cases() -> list[dict[str, Any]]:
    return _load(_CASES)["cases"]


def _report() -> dict[str, Any]:
    return _load(_REPORTS / "audio-modulation.json")


def _parameters(case: dict[str, Any]) -> AudioModulationParams:
    return AudioModulationParams.model_validate(case["effects"][0]["params"])


def test_case_file_has_exactly_three_single_effect_ladder_cases() -> None:
    """One tune-only case per weak/medium/strong value, nothing else."""
    cases = _cases()
    assert len(cases) == 3
    assert [case["id"] for case in cases] == list(_LABELS)
    assert len({case["id"] for case in cases}) == 3
    for case in cases:
        assert case["attempts"] == [0]
        assert len(case["effects"]) == 1
        assert case["effects"][0]["name"] == "audio_modulation"
        assert case["effects"][0]["name"] not in _FORBIDDEN_EFFECTS
    loaded = load_cases(_CASES)
    assert [case.id for case in loaded] == list(_LABELS)


def test_case_parameters_are_inside_the_natural_windows() -> None:
    """Every modulation value is validated and within its schema window."""
    windows = {
        "audio_modulation_depth_min": (0.1, 0.7),
        "audio_modulation_depth_max": (0.1, 0.7),
        "audio_modulation_echo_decay_min": (0.0, 0.6),
        "audio_modulation_echo_decay_max": (0.0, 0.6),
        "audio_modulation_reverb_room_min": (0.0, 0.7),
        "audio_modulation_reverb_room_max": (0.0, 0.7),
        "audio_modulation_compression_ratio_min": (2.0, 6.0),
        "audio_modulation_compression_ratio_max": (2.0, 6.0),
        "audio_modulation_rate_min": (0.5, 8.0),
        "audio_modulation_rate_max": (0.5, 8.0),
    }
    for case in _cases():
        params = case["effects"][0]["params"]
        model = _parameters(case)
        assert model.audio_modulation_enabled is True
        assert (
            params["audio_modulation_probability_min"],
            params["audio_modulation_probability_max"],
        ) == (1.0, 1.0)
        assert (
            params["audio_modulation_channel_skip_min"],
            params["audio_modulation_channel_skip_max"],
        ) == (0.0, 0.0)
        for field, (low, high) in windows.items():
            assert low <= params[field] <= high, (case["id"], field)
        assert not any("asset" in key or "dir" in key for key in params)


def test_ladder_strictly_grows_on_the_strength_parameters() -> None:
    """Weak < medium < strong on depth, echo, room and ratio; rate is fixed."""
    models = [_parameters(case) for case in _cases()]
    for field in ("depth", "echo_decay", "reverb_room", "compression_ratio"):
        values = [getattr(model, f"audio_modulation_{field}_min") for model in models]
        assert values[0] < values[1] < values[2], (field, values)
        maxima = [getattr(model, f"audio_modulation_{field}_max") for model in models]
        assert values == maxima
    rates = [model.audio_modulation_rate_min for model in models]
    assert rates == [4.0, 4.0, 4.0]
    assert rates == [model.audio_modulation_rate_max for model in models]


def test_invalid_or_duplicate_case_documents_are_rejected() -> None:
    """Out-of-window values, inverted ranges and duplicate ids fail."""
    with pytest.raises(ValidationError):
        AudioModulationParams.model_validate({"audio_modulation_depth_max": 0.71})
    with pytest.raises(ValidationError):
        AudioModulationParams.model_validate(
            {"audio_modulation_reverb_room_min": 0.8, "audio_modulation_reverb_room_max": 0.7}
        )
    duplicate = {
        "cases": [
            {
                "id": "dupe",
                "effects": [{"name": "audio_modulation", "params": {}}],
                "attempts": [0],
            },
            {
                "id": "dupe",
                "effects": [{"name": "audio_modulation", "params": {}}],
                "attempts": [0],
            },
        ]
    }
    with pytest.raises(ValidationError):
        CalibrationCases.model_validate(duplicate)


def test_report_matches_the_case_file_and_lists_three_values() -> None:
    """The report points at the committed cases and carries the same ladder."""
    report = _report()
    assert report["version"] == "v0.5.0"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["review_clip"] == "voice/53_02_04"
    assert report["case_file"] == "calibration/cases/v0.5.0/audio-modulation.json"
    assert report["lever"]["kind"] == "audio_modulation"
    assert report["lever"]["effect"] == "audio_modulation"
    assert report["lever"]["slot"] == "audio"
    values = report["values"]
    assert [value["label"] for value in values] == ["weak", "medium", "strong"]
    assert [value["case_id"] for value in values] == list(_LABELS)
    for value in values:
        assert value["effects"] == ["audio_modulation"]
        assert value["runs"] == 8 and value["successes"] == 8 and value["failures"] == 0
        assert set(_STRENGTH) <= set(value["strength_params"])
        assert value["applied"]["audio"] == "modify"
        for field in _STRENGTH:
            assert value["strength_params"][field] == round(value["strength_params"][field], 6)


def test_probe_matrix_is_three_by_eight_and_only_uses_judge_codes() -> None:
    """The valid probe covers every case and tune video exactly once."""
    probe = _report()["probe"]
    assert probe["judge_version"] == "2026-12-21.1"
    assert probe["valid"] is True
    assert probe["comparisons"] == 24
    assert probe["applied"] == 24 and probe["skipped"] == 0
    assert probe["passed"] + probe["failed"] == 24
    assert set(probe["failure_codes"]) <= _ALLOWED_CODES
    assert len(probe["matrix"]) == 24
    assert len(probe["videos"]) == 8
    seen = set()
    for row in probe["matrix"]:
        assert row["video_id"] in _TUNE_VIDEOS
        assert row["case_id"] in _LABELS
        assert set(row["failure_codes"]) <= _ALLOWED_CODES
        seen.add((row["case_id"], row["video_id"]))
        assert row["audio_broken"] == ("audio_fingerprint_match" not in row["failure_codes"])
        assert row["video_broken"] == ("video_fingerprint_match" not in row["failure_codes"])
        assert row["both_broken"] == (row["audio_broken"] and row["video_broken"])
        assert row["passed"] == (not row["failure_codes"])
    assert len(seen) == 24


def test_no_candidate_report_never_fakes_an_album_or_a_verdict() -> None:
    """Without a broken audio fingerprint the report stays honest and closed."""
    report = _report()
    probe = report["probe"]
    if probe["audio_broken"] == 0 and probe["passed"] == 0:
        assert report["status"] == "no_candidate"
        assert report["album"]["sent"] is False
        assert report["album"]["message_ids"] == []
        assert report["album"]["files"] == []
        assert report["verdicts"] == []
        assert report["rejected_effects"] == []
        assert report["precheck"]["status"] == "skipped_no_candidate"
        assert report["precheck"]["speech_audible"] == "not_reviewed_no_candidate"
    else:
        assert report["status"] in {"awaiting_verdict", "verdict_received"}
        assert report["album"]["sent"] is True
        assert report["album"]["message_ids"]


def test_precheck_and_size_facts_stay_below_the_strict_limit() -> None:
    """Every committed size fact is strictly below min(M, 2 * S)."""
    report = _report()
    assert report["precheck"]["format"] == "1080x1920"
    assert report["precheck"]["size"]["status"] == "below_limit"
    size = report["size"]
    assert size["max_output_bytes"] == 50_000_000
    assert size["source"] == "default"
    assert len(size["values"]) == 3
    for value in size["values"]:
        assert len(value["videos"]) == 8
        for row in value["videos"]:
            assert row["limit_bytes"] == min(row["max_output_bytes"], 2 * row["source_bytes"])
            assert row["actual_bytes"] < row["limit_bytes"]
            assert row["actual_bytes"] < 50_000_000
            assert row["status"] == "below_limit"
            assert row["cap_hit"] is False


def test_committed_text_has_no_absolute_paths_or_forbidden_metrics() -> None:
    """Reports keep placeholders only and stay within their size budgets."""
    payload = (_REPORTS / "audio-modulation.json").read_text(encoding="utf-8")
    summary = (_REPORTS / "audio-modulation.md").read_text(encoding="utf-8")
    for text in (payload, summary, _CASES.read_text(encoding="utf-8")):
        lowered = text.lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in lowered, token
    assert (_REPORTS / "audio-modulation.json").stat().st_size < 200_000
    assert (_REPORTS / "audio-modulation.md").stat().st_size < 100_000
    assert "$OUT" in payload and "$CORPUS_DIR" in payload
