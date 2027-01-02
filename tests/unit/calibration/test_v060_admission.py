"""Committed v0.6.0 admission: approval, verdicts, combo, size and skill."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.baseline_common import (
    DEFAULT_APPROVALS_PATH,
    load_approvals,
    resolve_profiles,
)
from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.render.profile_family_data import FAMILIES

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "calibration" / "reports" / "v0.6.0"
SUMMARY_JSON = REPORTS / "summary.json"
SUMMARY_MD = REPORTS / "summary.md"
EVIDENCE_JSON = REPORTS / "evidence.json"
EVIDENCE_MD = REPORTS / "evidence.md"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.6.0.json"
SKILL = ROOT / ".opencode" / "skills" / "effect-admission" / "SKILL.md"
CHORUS = "family/audio-chorus"
FLANGER = "family/audio-flanger"
COMPRESSION = "family/audio-compression"
JOINT = "family/audio-modulation-quiet-bed"
A_VERDICT = "Текущий эффект отклоняю целиком. Давай следующее."
B_VERDICT = "Одобряю самый слабый."
C_VERDICT = "Одобряю самый сильный."
NEW_VERDICTS = {
    "audio_chorus": "Одобряю самый сильный",
    "audio_flanger": "Одобряю самый жёсткий",
    "audio_compression": "Одобряю самый сильный",
}
MEDIA_TOKENS = ("/home/", "/tmp/", ".mp4", "@", "base64", "ssim", "psnr", "vmaf")
METRIC_KEYS = ('"score"', '"similarity"', '"threshold"', "face_preservation", "face_crop")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _approval() -> dict[str, Any]:
    return _load(APPROVAL)


def _summary() -> dict[str, Any]:
    return _load(SUMMARY_JSON)


def _visual() -> dict[str, Any]:
    return _approval()["visual_approval"]


def _family(family_id: str) -> Any:
    return next(family for family in FAMILIES if family.id == family_id)


def _params(family_id: str) -> dict[str, dict[str, Any]]:
    return {effect.name: dict(effect.params) for effect in _family(family_id).effects}


def test_approval_hashes_reports_and_lists_all_ids() -> None:
    """The record hashes both reports and names every approved family and profile."""
    record, summary = _approval(), _summary()
    assert (record["schema_version"], record["version"], record["status"]) == (
        1,
        "v0.6.0",
        "approved",
    )
    assert (record["approver"], record["date"]) == ("user", "2026-12-31")
    assert record["confirmation"]
    assert record["report"] == "calibration/reports/v0.6.0/summary.json"
    assert record["report_sha256"] == hashlib.sha256(SUMMARY_JSON.read_bytes()).hexdigest()
    assert record["report_markdown"] == "calibration/reports/v0.6.0/summary.md"
    assert record["report_markdown_sha256"] == hashlib.sha256(SUMMARY_MD.read_bytes()).hexdigest()
    approved = sorted(entry["id"] for entry in summary["families"])
    assert record["approved_family_ids"] == approved
    assert record["approved_profile_ids"] == sorted(
        entry["profile_id"] for entry in summary["profiles"]
    )
    evidence = _load(EVIDENCE_JSON)
    assert {item["profile_id"] for item in evidence["profiles"]} == set(
        record["approved_profile_ids"]
    )
    assert evidence["approved_family_count"] == len(record["approved_family_ids"]) == 25


def test_visual_approval_keeps_new_verdicts_and_range_rule() -> None:
    """New strong verdicts are verbatim and the upper-bound rule still applies."""
    visual = _visual()
    assert visual["date"] == "2026-12-31"
    for quote in (*NEW_VERDICTS.values(), A_VERDICT, B_VERDICT, C_VERDICT):
        assert quote in visual["messages"]
    assert "слабее и равные strong допустимы" not in visual["messages"]
    assert _approval()["confirmation"] == (
        "audio_chorus: «Одобряю самый сильный»; "
        "audio_flanger: «Одобряю самый жёсткий»; "
        "audio_compression: «Одобряю самый сильный»."
    )
    assert (
        visual["range_semantics"]
        == _summary()["range_semantics"]
        == {
            "verdict": "upper_bound",
            "range": "[engine_min, approved_max]",
            "below_allowed": True,
            "above_forbidden": True,
            "perebor": "lowers_upper_bound",
            "hernya": "rejects_effect",
            "exceptions": "only_if_user_names_separately",
            "applies_to": "all_current_and_future_effects_including_judge_update_cycles",
        }
    )
    assert visual["frame_format"] == {"width": 1080, "height": 1920, "aspect": "9:16"}
    assert "1080x1920" in visual["format_policy"]
    rejections = {entry["effect"]: entry for entry in visual["format_rejections"]}
    assert set(rejections) == {"aspect_ratio_fill", "pad"}
    assert (rejections["aspect_ratio_fill"]["shown"], rejections["pad"]["shown"]) == (True, False)


def test_video_block_keeps_cascade_without_edge_detect() -> None:
    """The v0.6.0 approval keeps the v0.5.0 cascade and its bounds."""
    video, params = _visual()["video"], _params("family/cascade-all-no-edge")
    assert video["cascade"] == "cascade-all-no-edge" and video["shown"] is True
    assert "edge_detect" not in video["effects"]
    assert set(video["effects"]) == set(params)
    assert params["brightness"]["brightness_max"] == 1.18
    assert params["rotate"] == {"rotate_min": 4.0, "rotate_max": 4.0}
    assert params["rotation_wobble"]["rotation_wobble_depth_max"] == 2.0
    assert video["upper_bound"]["brightness"] == 1.18
    assert video["upper_bound"]["rotate"] == 4.0
    assert (video["edge_detect"]["status"], video["edge_detect"]["shown_before_reject"]) == (
        "rejected",
        True,
    )


def test_new_audio_levers_are_approved_at_strong() -> None:
    """Each new effect has a strong verdict, an accepted range and a size check."""
    levers = {lever["effect"]: lever for lever in _visual()["audio_levers"]}
    assert set(levers) >= set(NEW_VERDICTS)
    for effect, verdict in NEW_VERDICTS.items():
        lever = levers[effect]
        assert (lever["status"], lever["approved_strength"], lever["shown"]) == (
            "approved",
            "strong",
            True,
        )
        assert lever["verdict"] == verdict
        assert lever["verdict_note"] == "weaker and equal strong values are allowed"
        assert lever["date"] == "2026-12-31"
        assert lever["message_id"] in {1966, 1969, 1972}
        accepted = lever["accepted"]
        assert lever["upper_bound"]
        for key, value in lever["upper_bound"].items():
            assert accepted.get(f"{key}_min") == value or accepted.get(f"{key}_max") == value, key
        assert accepted[f"{effect}_enabled"] is True
        for suffix in ("probability", "channel_skip"):
            assert (accepted[f"{effect}_{suffix}_min"], accepted[f"{effect}_{suffix}_max"]) == (
                1.0 if suffix == "probability" else 0.0,
                1.0 if suffix == "probability" else 0.0,
            )
        assert len(accepted) == 5 + 2 * len(lever["upper_bound"])
        size = lever["size_check"]
        assert size["actual_sizes_bytes"]["review_clip"] < size["limit_bytes"]
        assert size["ratio_to_source"] < 1.0 and size["cap_hit"] is False
        assert (size["status"], size["shown"], size["verdict"]) == ("passed", True, verdict)
    assert levers["audio_modulation"]["verdict"] == B_VERDICT
    assert levers["audio_modulation"]["upper_bound"] == "weak"
    assert levers["audio_quiet_bed"]["verdict"] == C_VERDICT
    assert levers["audio_time_warp"]["status"] == "rejected"


def test_effect_reports_record_the_approved_strong_verdicts() -> None:
    """Each committed effect report carries the same verdict as the approval."""
    levers = {lever["effect"]: lever for lever in _visual()["audio_levers"]}
    for effect, verdict in NEW_VERDICTS.items():
        stem = effect.replace("_", "-")
        report = _load(REPORTS / f"{stem}.json")
        markdown = (REPORTS / f"{stem}.md").read_text(encoding="utf-8")
        lever = levers[effect]
        assert report["status"] == "verdict_received"
        assert report["rejected_effects"] == []
        assert len(report["verdicts"]) == 1
        entry = report["verdicts"][0]
        assert entry["case_id"] == f"{stem}-strong"
        assert (entry["verdict"], entry["quote"]) == (verdict, verdict)
        assert entry["date"] == lever["date"] == "2026-12-31"
        assert entry["album_message_id"] == lever["message_id"]
        assert entry["upper_bound"] == lever["upper_bound"]
        assert (entry["accepted"], entry["rejected"], entry["effect_rejected"]) == (
            True,
            False,
            False,
        )
        assert "awaiting_verdict" not in json.dumps(report)
        assert "verdict_received" in markdown and verdict in markdown


def test_combo_records_honest_non_blocking_facts() -> None:
    """The combo report keeps both fingerprints, so its pass is not required."""
    combo = _approval()["combo"]
    assert combo["case_file"] == "calibration/cases/v0.6.0/combo-tune.json"
    assert combo["report"] == "calibration/reports/v0.6.0/combo-tune.json"
    assert combo["judge_version"] == "2026-12-21.1"
    assert (combo["comparisons"], combo["passed"], combo["failed"]) == (40, 0, 40)
    assert (combo["both_broken"], combo["both_fingerprints_broken"]) == (0, False)
    assert combo["judge_passed"] is False and combo["status"] == "no_pass"
    assert (combo["judge_errors"], combo["unverified"], combo["render_errors"]) == (0, 0, 0)
    assert (combo["qc_passed"], combo["format_passed"]) == (40, 40)
    assert len(combo["cases"]) == 5
    joint = next(case for case in combo["cases"] if case["kind"] == "audio")
    assert joint["case_id"] == "combo-v060-audio-b-weak-c-max"
    assert (joint["passed"], joint["failed"], joint["video_broken"]) == (0, 8, 0)
    assert "judge pass" in combo["pass_policy"]
    assert _approval()["status"] == "approved"


def test_size_policy_and_checks_are_strict() -> None:
    """S/M/L come from the review clip and every shown render stays below L."""
    record = _approval()
    assert record["size_policy"] == {
        "max_output_bytes": 50_000_000,
        "max_output_bytes_source": "default",
        "limit_formula": "min(max_output_bytes, 2 * source_size_bytes)",
        "review_clip": "voice/53_02_04",
        "source_size_bytes": 3_782_355,
        "limit_bytes": 7_564_710,
    }
    assert record["size_rejections"] == []
    checks = {check["effect"]: check for check in record["size_checks"]}
    assert set(checks) == {"audio_chorus", "audio_flanger", "audio_compression"}
    for check in checks.values():
        assert (check["source_size_bytes"], check["max_output_bytes"]) == (3_782_355, 50_000_000)
        assert check["limit_bytes"] == 7_564_710
        assert check["actual_sizes_bytes"]["review_clip"] < check["limit_bytes"]
        assert (check["cap_hit"], check["status"], check["shown"]) == (False, "passed", True)
        assert check["date"] == "2026-12-31" and check["verdict"] in NEW_VERDICTS.values()


def test_default_approval_legacy_and_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    """The default points at v0.8.0; legacy approvals still load explicitly."""
    assert Path("calibration/approvals/v0.8.0.json") == DEFAULT_APPROVALS_PATH
    assert not (ROOT / "calibration" / "approvals" / "v0.4.0.json").exists()
    monkeypatch.chdir(ROOT)
    assert (
        load_approvals(DEFAULT_APPROVALS_PATH)
        == _load(DEFAULT_APPROVALS_PATH)["approved_profile_ids"]
    )
    assert resolve_profiles(["calib/audio-chorus-71"], DEFAULT_APPROVALS_PATH) == [
        "calib/audio-chorus-71"
    ]
    for version in ("v0.1.0", "v0.2.0", "v0.3.0", "v0.5.0"):
        path = ROOT / "calibration" / "approvals" / f"{version}.json"
        assert load_approvals(path) == _load(path)["approved_profile_ids"]
    assert len(EFFECT_REGISTRY) == 68
    for name in (*NEW_VERDICTS, "audio_time_warp"):
        assert name in EFFECT_REGISTRY


def test_artifacts_have_no_media_or_judge_metrics() -> None:
    """Approval, evidence and summary stay relative and free of judge metrics."""
    paths = (APPROVAL, EVIDENCE_JSON, EVIDENCE_MD, SUMMARY_JSON, SUMMARY_MD)
    for path in paths:
        text = path.read_text(encoding="utf-8").lower()
        for token in MEDIA_TOKENS:
            assert token not in text, (path.name, token)
        for key in METRIC_KEYS:
            assert key not in text, (path.name, key)
        assert re.search(r"(?<![\w.])/(?:home|tmp|users|root)/", text) is None
    assert SUMMARY_JSON.stat().st_size < 200_000
    assert SUMMARY_MD.stat().st_size < 100_000
    assert EVIDENCE_JSON.stat().st_size < 200_000
    assert EVIDENCE_MD.stat().st_size < 100_000


def test_skill_documents_v060_slots_history_and_policy() -> None:
    """The skill lists the new audio options and keeps the v0.5.0 history."""
    text = " ".join(SKILL.read_text(encoding="utf-8").split())
    for needle in (
        "family/audio-chorus",
        "family/audio-flanger",
        "family/audio-compression",
        "family/audio-modulation-quiet-bed",
        "audio_chorus` strong (альбом 1966)",
        "audio_flanger` strong (1969)",
        "audio_compression` strong (1972)",
        "both_fingerprints_broken=false",
        "pass судьи не блокирует",
        "default approval v0.7.0",
        "1080x1920",
        "верхний предел",
        A_VERDICT,
        B_VERDICT,
        C_VERDICT,
    ):
        assert needle in text, needle
    for banned in ("audio_replace", "audio_noise", "edge_detect"):
        assert f"`{banned}`" in text or banned in text
    assert "/home/" not in text and ".mp4" not in text
