"""Committed v0.5.0 quiet-bed case and report invariants."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from video_uniq_engine.calibration.cases import load_cases
from video_uniq_engine.schemas.effect.audio_params import AudioQuietBedParams

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.5.0" / "audio-quiet-bed.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.5.0"
_REPORT_JSON = _REPORTS / "audio-quiet-bed.json"
_REPORT_MD = _REPORTS / "audio-quiet-bed.md"
_LABELS = ("weak", "medium", "strong")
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


def _load(path: Path) -> dict[str, Any]:
    """Load one committed JSON document."""
    return json.loads(path.read_text(encoding="utf-8"))


def _cases() -> tuple[dict[str, Any], ...]:
    """Return the raw case documents."""
    return tuple(_load(_CASES)["cases"])


def test_case_file_is_exactly_three_increasing_quiet_bed_cases() -> None:
    """Three unique tune cases carry one quiet bed with 0.10 < 0.175 < 0.25."""
    raw = _cases()
    assert len(raw) == 3
    loaded = load_cases(_CASES)
    assert len(loaded) == 3
    assert [case.id for case in loaded] == [
        "audio-quiet-bed-weak",
        "audio-quiet-bed-medium",
        "audio-quiet-bed-strong",
    ]
    assert len({case.id for case in loaded}) == 3

    levels: list[float] = []
    for document in raw:
        assert document["attempts"] == [0]
        assert len(document["effects"]) == 1
        effect = document["effects"][0]
        assert effect["name"] == "audio_quiet_bed"
        assert set(effect["params"]) & _FORBIDDEN_EFFECTS == set()
        params = AudioQuietBedParams.model_validate(effect["params"])
        assert params.audio_quiet_bed_enabled is True
        assert params.audio_quiet_bed_probability_min == 1.0
        assert params.audio_quiet_bed_probability_max == 1.0
        assert params.audio_quiet_bed_level_min == params.audio_quiet_bed_level_max
        assert 0.10 <= params.audio_quiet_bed_level_min <= 0.25
        assert not any("skip" in name for name in effect["params"])
        text = json.dumps(document).lower()
        assert "audio_replace" not in text
        assert "audio_noise" not in text
        assert "asset" not in text
        levels.append(params.audio_quiet_bed_level_min)
    assert levels == sorted(levels) and len(set(levels)) == 3
    assert levels == [0.1, 0.175, 0.25]


def test_case_file_has_no_paths_media_or_duplicate_effects() -> None:
    """The case document stays path-free and never repeats an effect."""
    text = _CASES.read_text(encoding="utf-8")
    for token in _FORBIDDEN_TOKENS:
        assert token not in text.lower(), token
    for document in _cases():
        names = [effect["name"] for effect in document["effects"]]
        assert len(names) == len(set(names)) == 1
        assert all(name == "audio_quiet_bed" for name in names)


def test_report_matches_the_three_case_values() -> None:
    """The report mirrors the three cases with the exact applied parameters."""
    report = _load(_REPORT_JSON)
    assert report["version"] == "v0.5.0"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["review_clip"] == "voice/53_02_04"
    assert report["case_file"] == "calibration/cases/v0.5.0/audio-quiet-bed.json"
    assert report["lever"] == {
        "kind": "audio_quiet_bed",
        "effect": "audio_quiet_bed",
        "slot": "audio",
        "selection_reason": report["lever"]["selection_reason"],
        "ladder_parameter": "audio_quiet_bed_level",
    }
    values = report["values"]
    assert [value["label"] for value in values] == list(_LABELS)
    assert len(values) == 3
    levels = [value["level"] for value in values]
    assert levels == [0.1, 0.175, 0.25]
    assert [value["bed_percent"] for value in values] == [10.0, 17.5, 25.0]
    for value in values:
        assert value["case_id"] == f"audio-quiet-bed-{value['label']}"
        assert value["effects"] == ["audio_quiet_bed"]
        assert value["effects"].count("audio_quiet_bed") == 1
        assert value["runs"] == 8 and value["successes"] == 8 and value["failures"] == 0
        params = AudioQuietBedParams.model_validate(value["params"])
        assert params.audio_quiet_bed_probability_min == 1.0
        assert params.audio_quiet_bed_probability_max == 1.0
        assert params.audio_quiet_bed_enabled is True
        assert params.audio_quiet_bed_level_min == params.audio_quiet_bed_level_max
        assert params.audio_quiet_bed_level_min == value["level"]
        assert value["applied"]["probability"] == 1.0
        assert value["applied"]["level"] == value["level"]
        assert round(value["applied"]["level"], 6) == value["applied"]["level"]


def test_report_probe_is_the_honest_no_candidate_matrix() -> None:
    """All 24 comparisons keep both fingerprints, so no case is a candidate."""
    probe = _load(_REPORT_JSON)["probe"]
    assert probe["judge_version"] == "2026-12-21.1"
    assert probe["renders"] == probe["comparisons"] == 24
    assert probe["passed"] + probe["failed"] == 24
    assert probe["passed"] == 0 and probe["failed"] == 24
    assert probe["audio_broken"] == probe["video_broken"] == probe["both_broken"] == 0
    assert set(probe["failure_codes"]) == _ALLOWED_CODES
    assert probe["failure_codes"] == {
        "video_fingerprint_match": 24,
        "audio_fingerprint_match": 24,
    }
    assert probe["applied"] == 24 and probe["skipped"] == 0

    matrix = probe["matrix"]
    assert len(matrix) == 8
    assert {row["video_id"] for row in matrix} == {
        "music/009",
        "music/010",
        "music/011",
        "music/022",
        "music/023",
        "voice/53_02_04",
        "voice/53_02_05",
        "voice/53_02_06",
    }
    for row in matrix:
        for label in _LABELS:
            cell = row[label]
            assert cell == {
                "passed": 0,
                "failed": 1,
                "audio_broken": 0,
                "video_broken": 0,
                "both_broken": 0,
            }


def test_report_size_and_precheck_never_claim_an_unshown_candidate() -> None:
    """Every render is below L while the subjective precheck stayed unrun."""
    report = _load(_REPORT_JSON)
    size = report["size"]
    assert size["S"] == 3782355
    assert size["M"] == 50000000
    assert size["L"] == min(size["M"], 2 * size["S"]) == 7564710
    for value in report["values"]:
        row = size["values"][value["label"]]
        assert row["actual"] < size["L"]
        assert row["actual"] < size["M"]
        assert row["status"] == "pass"
        assert row["cap_hit"] is False
        assert row["ratio_source"] < 1.0
    assert size["all_renders"]["count"] == 24
    assert size["all_renders"]["all_under_limit"] is True
    assert size["all_renders"]["cap_hits"] == 0

    precheck = report["precheck"]
    assert precheck["status"] == "not_run"
    assert precheck["reason"] == "no_candidate"
    assert precheck["format"] == "1080x1920"
    assert precheck["original_audible_dominant"] is None
    assert precheck["speech_foreground"] is None
    assert precheck["bed_clean_no_noise_no_hiss"] is None
    assert precheck["frames"] == 0


def test_report_does_not_invent_an_album_or_verdict() -> None:
    """No candidate means no album, no message and no verdict."""
    report = _load(_REPORT_JSON)
    assert report["status"] == "no_candidate"
    album = report["album"]
    assert album["sent"] is False
    assert album["message_id"] is None
    assert album["files"] == [] and album["captions"] == []
    assert album["batches"] == 0
    assert album["reason"] == "no_candidate"
    verdict = report["verdict"]
    assert verdict["verdict"] is None
    assert verdict["quote"] is None
    assert verdict["date"] is None
    assert verdict["accepted"] is False
    assert verdict["upper_bound"] is None
    assert verdict["rejected"] is False
    assert verdict["shown_before_reject"] is False
    assert report["rejected_effects"] == []


def test_committed_reports_are_compact_and_free_of_forbidden_tokens() -> None:
    """Both reports respect size limits and the black-box token policy."""
    assert _REPORT_JSON.stat().st_size < 200_000
    assert _REPORT_MD.stat().st_size < 100_000
    for path in (_CASES, _REPORT_JSON, _REPORT_MD):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, (path.name, token)
    markdown = _REPORT_MD.read_text(encoding="utf-8")
    assert "no_candidate" in markdown
    assert "audio_quiet_bed" in markdown
    assert "0.10" in markdown and "0.25" in markdown


@pytest.mark.parametrize("level", [0.09, 0.251])
def test_case_schema_rejects_levels_outside_the_supported_bed(level: float) -> None:
    """A level outside 0.10..0.25 cannot enter a case."""
    with pytest.raises(ValidationError):
        AudioQuietBedParams(
            audio_quiet_bed_level_min=level,
            audio_quiet_bed_level_max=level,
        )
