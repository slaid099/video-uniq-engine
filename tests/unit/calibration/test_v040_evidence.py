"""Committed v0.4.0 audio ladder case and rejected evidence invariants."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.cases import build_case_profile, load_cases
from video_uniq_engine.schemas.qc.models import DEFAULT_MAX_OUTPUT_BYTES

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.4.0"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.4.0"
_LADDERS = _CASES / "ladders.json"
_PROBE = _REPORTS / "probe.json"
_EVIDENCE_JSON = _REPORTS / "evidence.json"
_EVIDENCE_MD = _REPORTS / "evidence.md"
_REVIEW_CLIP = "voice/53_02_04"
_ALBUM_ID = 1945
_LABELS = ("weak", "medium", "strong")
_CASE_IDS = {label: f"ladder-audio-replace-{label}" for label in _LABELS}
_STRENGTHS = {"weak": 0.4, "medium": 0.7, "strong": 1.0}
_SEEDS = {
    "weak": 12642496149623385075,
    "medium": 5352209410709014949,
    "strong": 14858166484218522215,
}
_ACTUAL_BYTES = {"weak": 3613560, "medium": 3616296, "strong": 3621437}
_RATIOS = {"weak": 0.955, "medium": 0.956, "strong": 0.957}
_BASELINE_CODES = {
    "weak": ["video_fingerprint_match", "audio_fingerprint_match"],
    "medium": ["video_fingerprint_match"],
    "strong": ["video_fingerprint_match", "audio_fingerprint_match"],
}
_PROBE_CODES = {
    "probe-audio-replace-weak": {"video_fingerprint_match": 8, "audio_fingerprint_match": 8},
    "probe-audio-replace-medium": {"video_fingerprint_match": 8, "audio_fingerprint_match": 7},
    "probe-audio-replace-strong": {"video_fingerprint_match": 8, "audio_fingerprint_match": 5},
}
_QUOTE = "ничего не слышно, даже на самой слабой версии, слишком сильный шум"
_VERDICT = "ок / перебор / херня"
_FORBIDDEN_TOKENS = re.findall(
    r"\S+",
    "ssim psnr vmaf face_preservation face_crop similarity score threshold "
    "control spot_check contact_sheets /home/ /tmp/ .mp4 base64",
)
_ABSOLUTE_PATH = re.compile(r"(?<![\w$-])/(?:home|tmp|var|mnt|opt|usr)/")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _ladder_cases() -> dict[str, Any]:
    return {case.id: case for case in load_cases(_LADDERS)}


def _check_clean(document: dict[str, Any]) -> None:
    text = json.dumps(document, ensure_ascii=False).lower()
    for token in _FORBIDDEN_TOKENS:
        assert token not in text, token
    assert _ABSOLUTE_PATH.search(text) is None


def test_ladders_are_the_first_audio_probe_candidate_on_one_clip() -> None:
    """The committed ladders hold exactly the first audio probe candidate."""
    probe = _load(_PROBE)
    probe_cases = {case["case_id"]: case for case in probe["cases"]}
    first = probe_cases[probe["candidates"][0]]
    assert first["kind"] == "solo"
    assert first["effects"] == ["audio_replace"]
    assert first["audio_candidate"] is True

    document = _load(_LADDERS)
    assert set(document) == {"cases"}
    assert [case["id"] for case in document["cases"]] == [_CASE_IDS[label] for label in _LABELS]
    cases = _ladder_cases()
    assert set(cases) == set(_CASE_IDS.values())
    assert _load(_EVIDENCE_JSON)["review_clip"] == _REVIEW_CLIP

    for label in _LABELS:
        case = cases[_CASE_IDS[label]]
        assert case.attempts == (0,) and len(case.effects) == 1
        effect = case.effects[0]
        assert effect.name == "audio_replace"
        params = effect.params
        assert params["audio_replace_enabled"] is True
        assert params["audio_replace_dir"] == "audio"
        assert params["audio_replace_required"] is True
        assert params["audio_replace_probability_min"] == 1.0
        assert params["audio_replace_probability_max"] == 1.0
        assert params["audio_replace_channel_skip_min"] == 0.0
        assert params["audio_replace_channel_skip_max"] == 0.0
        assert params["audio_replace_strength_min"] == _STRENGTHS[label]
        assert params["audio_replace_strength_max"] == _STRENGTHS[label]
        build_case_profile(case)
        text = json.dumps(params)
        assert "/" not in text and ".mp4" not in text
    assert _STRENGTHS["weak"] < _STRENGTHS["medium"] < _STRENGTHS["strong"]


def _check_probe(evidence: dict[str, Any], probe: dict[str, Any]) -> None:
    assert evidence["probe"]["path"] == "calibration/reports/v0.4.0/probe.json"
    assert evidence["probe"]["judge_version"] == probe["judge_version"] == "2026-12-21.1"
    assert evidence["probe"]["candidates"] == probe["candidates"]
    entries = {entry["case_id"]: entry for entry in evidence["probe"]["cases"]}
    source = {case["case_id"]: case for case in probe["cases"]}
    assert set(entries) == set(_PROBE_CODES)
    for case_id, codes in _PROBE_CODES.items():
        entry = entries[case_id]
        assert entry["failure_codes"] == codes
        assert (entry["comparisons"], entry["passed"], entry["failed"]) == (8, 0, 8)
        assert entry["audio_candidate"] is source[case_id]["audio_candidate"]


def _check_baseline(evidence: dict[str, Any]) -> None:
    baseline = evidence["baseline"]
    assert baseline["ok"] is True and baseline["judge_version"] == "2026-12-21.1"
    assert (baseline["comparisons"], baseline["passed"], baseline["failed"]) == (3, 0, 3)
    assert baseline["unverified"] == baseline["judge_errors"] == baseline["render_errors"] == 0
    assert baseline["failure_codes"] == {
        "video_fingerprint_match": 3,
        "audio_fingerprint_match": 2,
    }
    invalid = baseline["repo_manifest_attempt"]
    assert invalid["ok"] is False and invalid["accepted"] is False
    assert invalid["render_errors"] == invalid["missing_renders"] == 21
    assert invalid["comparisons"] == 3


def test_evidence_records_probe_baseline_and_candidate() -> None:
    """Probe and baseline facts are copied honestly from the committed reports."""
    evidence = _load(_EVIDENCE_JSON)
    probe = _load(_PROBE)
    assert (evidence["version"], evidence["work_order"]) == ("v0.4.0", "audio-ladder-v040")
    assert evidence["split"] == "tune"
    assert evidence["review_clip"] == _REVIEW_CLIP
    assert evidence["case_file"] == "calibration/cases/v0.4.0/ladders.json"
    candidate = evidence["candidate"]
    assert (candidate["effect"], candidate["slot"]) == ("audio_replace", "audio")
    assert candidate["family_id"] == "ladder-audio-replace"
    assert candidate["source_case_id"] == probe["candidates"][0]
    _check_probe(evidence, probe)
    _check_baseline(evidence)

    sweep = evidence["sweep"]
    assert (sweep["ok"], sweep["runs"], sweep["successes"]) == (True, 3, 3)
    assert sweep["failures"] == 0 and sweep["renders"] == 3
    assert evidence["external"]["content_id_judge_version"] == "2026-12-21.1"
    assert evidence["rerun_commands"]


def test_evidence_records_three_rejected_values() -> None:
    """All three values carry their strength, seed, run and honest baseline."""
    evidence = _load(_EVIDENCE_JSON)
    cases = _ladder_cases()
    values = evidence["values"]
    assert [value["label"] for value in values] == list(_LABELS)
    assert [value["case_id"] for value in values] == [_CASE_IDS[label] for label in _LABELS]
    assert (evidence["runs"], evidence["successes"], evidence["failures"]) == (3, 3, 0)
    for value in values:
        label = value["label"]
        assert value["effects"] == ["audio_replace"]
        assert value["params"] == cases[value["case_id"]].effects[0].params
        assert (value["strength"], value["probability"]) == (_STRENGTHS[label], 1.0)
        assert value["channel_skip"] == 0.0
        assert value["applied"] is True and value["seed"] == _SEEDS[label]
        assert (value["runs"], value["successes"], value["failures"]) == (1, 1, 0)
        assert value["baseline"] == {
            "status": "failed",
            "passed": False,
            "failure_codes": _BASELINE_CODES[label],
        }
        assert value["status"] == "rejected"
    assert len({value["seed"] for value in values}) == 3


def _check_integrity(values: dict[str, dict[str, Any]]) -> None:
    for value in values.values():
        assert (value["frame_format"], value["fps"]) == ("1080x1920", 24.0)
        assert value["duration_s"] == 5.167
        assert value["video_unchanged"] is True and value["audio_stream"] is True
        assert (value["audio_sample_rate_hz"], value["audio_channels"]) == (32000, 2)
        assert value["audio_channel_layout"] == "stereo"
        assert value["audio_level"] == value["frames"] == value["screen_check"] == "passed"


def _check_size(evidence: dict[str, Any], values: dict[str, dict[str, Any]]) -> None:
    size = evidence["size"]
    assert size["source_size_bytes"] == 3782355
    assert size["max_output_bytes"] == DEFAULT_MAX_OUTPUT_BYTES == 50_000_000
    assert size["limit_bytes"] == min(size["max_output_bytes"], 2 * size["source_size_bytes"])
    assert size["limit_bytes"] == 7564710
    for label, actual in _ACTUAL_BYTES.items():
        assert size["actual_bytes"][label] == actual
        assert actual < size["limit_bytes"] and actual < size["max_output_bytes"]
        assert size["ratio_to_source"][label] == _RATIOS[label]
        assert size["ratio_to_source"][label] == pytest.approx(actual / 3782355, abs=0.001)
        assert values[label]["actual_bytes"] == actual
        assert values[label]["ratio_to_source"] == size["ratio_to_source"][label]
        assert values[label]["cap_hit"] is False and values[label]["size_status"] == "passed"
    assert size["cap_hit"] is False and size["status"] == "passed"


def _check_album(evidence: dict[str, Any]) -> None:
    album = evidence["album"]
    assert (album["files"], len(album["captions"]), album["message_id"]) == (3, 3, _ALBUM_ID)
    assert album["sent"] is True and album["status"] == "shown"
    for caption, label in zip(album["captions"], _LABELS, strict=True):
        assert caption.startswith(f"{label} — {_CASE_IDS[label]}.")
        assert "audio_replace" in caption and "ladder-audio-replace" in caption
        assert "слот audio" in caption and _REVIEW_CLIP in caption
        for case_id in _CASE_IDS.values():
            assert case_id in caption
        for strength in _STRENGTHS.values():
            assert f"strength {strength}" in caption
        assert "probability 1.0" in caption and "channel_skip 0.0" in caption
        assert _VERDICT in caption and "верхнего предела" in caption


def _check_verdict(evidence: dict[str, Any]) -> None:
    assert evidence["verdict"] == {
        "verdict": "херня",
        "quote": _QUOTE,
        "date": "2026-12-28",
        "album_message_id": _ALBUM_ID,
        "review_clip": _REVIEW_CLIP,
        "interpretation": "rejected_wholly",
        "upper_bound_lowered": False,
        "resend": False,
        "admission_started": False,
    }
    assert evidence["rejected"] is True and evidence["effect_status"] == "rejected"
    assert evidence["status"] == "rejected"
    rejected = evidence["rejected_effects"]
    assert [entry["effect"] for entry in rejected] == ["audio_replace"]
    assert rejected[0]["slot"] == "audio" and rejected[0]["status"] == "rejected"
    assert rejected[0]["case_ids"] == [_CASE_IDS[label] for label in _LABELS]
    assert rejected[0]["upper_bound_lowered"] is False


def test_evidence_records_integrity_size_album_and_rejected_verdict() -> None:
    """Format, strict size, the single album and the rejected verdict are recorded."""
    evidence = _load(_EVIDENCE_JSON)
    values = {value["label"]: value for value in evidence["values"]}
    _check_integrity(values)
    _check_size(evidence, values)
    _check_album(evidence)
    _check_verdict(evidence)
    _check_clean(evidence)
    markdown = _EVIDENCE_MD.read_text(encoding="utf-8")
    assert _QUOTE in markdown and str(_ALBUM_ID) in markdown


def test_evidence_is_compact_and_carries_no_forbidden_tokens_or_paths() -> None:
    """Evidence stays compact and free of metrics, media and host paths."""
    text = _EVIDENCE_JSON.read_text(encoding="utf-8")
    markdown = _EVIDENCE_MD.read_text(encoding="utf-8")
    for token in _FORBIDDEN_TOKENS:
        assert token not in text.lower(), token
        assert token not in markdown.lower(), token
    assert _ABSOLUTE_PATH.search(text) is None
    assert _ABSOLUTE_PATH.search(markdown) is None
    assert _EVIDENCE_JSON.stat().st_size < 200 * 1024
    assert _EVIDENCE_MD.stat().st_size < 100 * 1024


def test_rejected_evidence_fails_closed_on_boundaries() -> None:
    """Oversize, a missing album, an invented verdict or a metric token are rejected."""
    base = _load(_EVIDENCE_JSON)
    broken = copy.deepcopy(base)
    broken["values"][0]["actual_bytes"] = broken["size"]["limit_bytes"]
    with pytest.raises(AssertionError):
        _check_size(broken, {value["label"]: value for value in broken["values"]})
    broken = copy.deepcopy(base)
    broken["album"]["sent"] = False
    with pytest.raises(AssertionError):
        _check_album(broken)
    broken = copy.deepcopy(base)
    broken["verdict"]["verdict"] = "ок"
    with pytest.raises(AssertionError):
        _check_verdict(broken)
    broken = copy.deepcopy(base)
    broken["candidate"]["rule"] = "similarity"
    with pytest.raises(AssertionError):
        _check_clean(broken)
