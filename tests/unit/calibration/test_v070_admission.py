"""Committed v0.7.0 admission: approval, verdicts, combo, size and skill."""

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
from video_uniq_engine.render.channel_profiles import CHANNEL_SLOTS, SLOT_OPTIONS
from video_uniq_engine.render.profile_family_data import FAMILIES

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "calibration" / "reports" / "v0.7.0"
SUMMARY_JSON = REPORTS / "summary.json"
SUMMARY_MD = REPORTS / "summary.md"
EVIDENCE_JSON = REPORTS / "evidence.json"
EVIDENCE_MD = REPORTS / "evidence.md"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.7.0.json"
SKILL = ROOT / ".opencode" / "skills" / "effect-admission" / "SKILL.md"
EQ = "family/audio-eq-tilt"
EXPAND = "family/audio-stereo-expand"
ROOM = "family/audio-room-reverb"
JOINT = "family/audio-chorus-flanger-compression-modulation-quiet-bed"
VIDEO = "family/cascade-all-no-edge"
EQ_VERDICT = "Он несколько эффектов не прислал в телегу, одобряя всё по самому сильному."
EXPAND_VERDICT = "Он мне в телегу сейчас прислал, одобряю самый сильный вариант."
ROOM_VERDICT = "Одобряю по самому сильному."
RULE = (
    "Там ничего не выдумывай. Всё только по моему одобрению. Если он что-то мне не прислал, "
    "не надо это одобрять. Что я не знаю, правильно ли ты меня понимаешь или нет. Я сказал, "
    "по самому сильному одобряем то, что он мне прислал в Телеграм."
)
NEW_VERDICTS = {
    "audio_eq_tilt": EQ_VERDICT,
    "audio_stereo_expand": EXPAND_VERDICT,
    "audio_room_reverb": ROOM_VERDICT,
}
OLD_VERDICTS = {
    "audio_time_warp": "Текущий эффект отклоняю целиком. Давай следующее.",
    "audio_modulation": "Одобряю самый слабый.",
    "audio_quiet_bed": "Одобряю самый сильный.",
    "audio_chorus": "Одобряю самый сильный",
    "audio_flanger": "Одобряю самый жёсткий",
    "audio_compression": "Одобряю самый сильный",
}
MEDIA_TOKENS = ("/home/", "/tmp/", ".mp4", "@", "base64", "ssim", "psnr", "vmaf")
METRIC_KEYS = ('"score"', '"similarity"', '"threshold"', "face_preservation", "face_crop")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _lever(effect: str) -> dict[str, Any]:
    return next(
        item
        for item in _load(APPROVAL)["visual_approval"]["audio_levers"]
        if item["effect"] == effect
    )


def test_approval_hashes_reports_and_lists_all_ids() -> None:
    """Approval points at the summary bytes and lists every approved id."""
    record, summary = _load(APPROVAL), _load(SUMMARY_JSON)
    assert (
        record["schema_version"],
        record["version"],
        record["status"],
        record["approver"],
        record["date"],
    ) == (1, "v0.7.0", "approved", "user", "2027-01-01")
    assert record["report"] == "calibration/reports/v0.7.0/summary.json"
    assert record["report_sha256"] == hashlib.sha256(SUMMARY_JSON.read_bytes()).hexdigest()
    assert record["report_markdown"] == "calibration/reports/v0.7.0/summary.md"
    assert record["report_markdown_sha256"] == hashlib.sha256(SUMMARY_MD.read_bytes()).hexdigest()
    approved = sorted(family.id for family in FAMILIES if family.status == "approved")
    assert record["approved_family_ids"] == approved
    assert record["approved_profile_ids"] == sorted(
        entry["profile_id"] for entry in summary["profiles"]
    )
    for verdict in NEW_VERDICTS.values():
        assert verdict in record["confirmation"]
    assert RULE in record["confirmation"]


def test_visual_approval_keeps_verbatim_verdicts_and_range_rule() -> None:
    """Every new album verdict is verbatim, and the range rule is upper-bound."""
    visual = _load(APPROVAL)["visual_approval"]
    assert visual["range_semantics"] == {
        "verdict": "upper_bound",
        "range": "[engine_min, approved_max]",
        "below_allowed": True,
        "above_forbidden": True,
        "perebor": "lowers_upper_bound",
        "hernya": "rejects_effect",
        "exceptions": "only_if_user_names_separately",
        "applies_to": "all_current_and_future_effects_including_judge_update_cycles",
    }
    assert visual["frame_format"] == {"width": 1080, "height": 1920, "aspect": "9:16"}
    assert visual["message_ids"] == {
        "audio-chorus": 1966,
        "audio-flanger": 1969,
        "audio-compression": 1972,
        "audio-eq-tilt": 1978,
        "audio-stereo-expand": 1983,
        "audio-room-reverb": 1986,
    }
    assert set(NEW_VERDICTS.values()) <= set(visual["messages"])
    for verdict in OLD_VERDICTS.values():
        assert verdict in visual["messages"]
    assert RULE in visual["messages"]
    assert {item["effect"] for item in visual["format_rejections"]} == {
        "aspect_ratio_fill",
        "pad",
    }


def test_visual_approval_keeps_video_and_audio_levers() -> None:
    """The v0.6.0 cascade and the five audio levers stay approved and bounded."""
    visual = _load(APPROVAL)["visual_approval"]
    video = visual["video"]
    assert video["cascade"] == "cascade-all-no-edge"
    assert "edge_detect" not in video["effects"]
    assert video["upper_bound"]["brightness"] == 1.18
    assert video["upper_bound"]["rotate"] == 4.0
    assert video["upper_bound"]["rotation_wobble"] == 2.0
    assert video["upper_bound"]["self_blur"]["scale"] == 0.85
    assert video["upper_bound"]["self_blur"]["assets"] is False
    assert video["approval"] == "calibration/approvals/v0.6.0.json"
    levers = visual["audio_levers"]
    assert len(levers) == 9
    assert [item["effect"] for item in levers] == [
        "audio_time_warp",
        "audio_modulation",
        "audio_quiet_bed",
        "audio_chorus",
        "audio_flanger",
        "audio_compression",
        "audio_eq_tilt",
        "audio_stereo_expand",
        "audio_room_reverb",
    ]
    assert levers[0]["status"] == "rejected" and levers[0]["shown_before_reject"] is True
    for effect, verdict in NEW_VERDICTS.items():
        lever = _lever(effect)
        assert (lever["status"], lever["approved_strength"], lever["shown"]) == (
            "approved",
            "strong",
            True,
        )
        assert lever["verdict"] == verdict
        assert lever["upper_bound"] == lever["values"]
        assert lever["format_check"] == "passed"
        assert len(lever["values_shown"]) == 3
    assert visual["audio"]["values"]["audio_quiet_bed_level"] == 0.25


def test_size_policy_and_checks_are_consistent() -> None:
    """Every shown album is strictly below L and records actual numbers."""
    record = _load(APPROVAL)
    policy = record["size_policy"]
    assert policy == {
        "max_output_bytes": 50_000_000,
        "max_output_bytes_source": "default",
        "limit_formula": "min(max_output_bytes, 2 * source_size_bytes)",
        "review_clip": "voice/53_02_04",
        "source_size_bytes": 3_782_355,
        "limit_bytes": 7_564_710,
    }
    assert record["size_rejections"] == []
    checks = record["size_checks"]
    assert len(checks) == 6
    for check in checks:
        assert (check["source_size_bytes"], check["max_output_bytes"]) == (3_782_355, 50_000_000)
        assert check["limit_bytes"] == 7_564_710
        assert check["actual_sizes_bytes"]["review_clip"] < check["limit_bytes"]
        assert (check["cap_hit"], check["status"], check["shown"]) == (False, "passed", True)
    for effect, verdict in NEW_VERDICTS.items():
        check = next(
            item for item in checks if item["effect"] == effect and item["date"] == "2027-01-01"
        )
        assert check["verdict"] == verdict
        assert check["case_id"] == f"{effect.replace('_', '-')}-strong"


def test_combo_records_honest_non_blocking_facts() -> None:
    """The combo report facts are honest and judge pass is not required."""
    combo = _load(APPROVAL)["combo"]
    assert combo["case_file"] == "calibration/reports/v0.7.0/combo-tune.json"
    assert combo["report"] == "calibration/reports/v0.7.0/combo-tune.json"
    assert combo["judge_version"] == "2026-12-21.1"
    assert (combo["comparisons"], combo["passed"], combo["failed"]) == (48, 0, 48)
    assert (combo["both_fingerprints_broken"], combo["judge_passed"]) == (False, False)
    assert (combo["both_broken"], combo["unverified"], combo["judge_errors"]) == (0, 0, 0)
    assert combo["status"] == "no_pass"
    assert (combo["qc_passed"], combo["format_passed"]) == (48, 48)
    assert len(combo["cases"]) == 6
    assert combo["pass_policy"] == (
        "judge pass and both_fingerprints_broken are not admission preconditions"
    )
    for key in ("chorus", "flanger", "compression", "b", "c"):
        assert key in combo["levers"]


def test_evidence_and_summary_agree_on_families_slots_and_profiles() -> None:
    """Evidence, summary and approval agree on ids, ranges and judge counts."""
    summary, evidence, approval = _load(SUMMARY_JSON), _load(EVIDENCE_JSON), _load(APPROVAL)
    approved = sorted(family.id for family in FAMILIES if family.status == "approved")
    assert (summary["version"], evidence["version"]) == ("v0.7.0", "v0.7.0")
    assert evidence["approved_family_count"] == len(approved) == 29
    assert {entry["id"] for entry in summary["families"]} == set(approved)
    assert summary["slots"] == {slot: list(SLOT_OPTIONS[slot]) for slot in CHANNEL_SLOTS}
    assert evidence["visual_approval"] == summary["visual_approval"]
    assert evidence["combo"] == summary["combo"]
    assert {item["profile_id"] for item in evidence["profiles"]} == set(
        approval["approved_profile_ids"]
    )
    assert (summary["external"]["content_id_judge_version"], evidence["judge_version"]) == (
        "2026-12-21.1",
        "2026-12-21.1",
    )
    assert summary["probe"]["totals"]["comparisons"] == 120
    assert summary["probe"]["totals"]["passed"] == 0
    assert summary["probe"]["totals"]["failed"] == 120
    assert evidence["both_fingerprints_broken"] is False
    for family_id in (EQ, EXPAND, ROOM, JOINT):
        family = next(family for family in FAMILIES if family.id == family_id)
        entry = next(item for item in summary["families"] if item["id"] == family_id)
        assert entry == json.loads(family.model_dump_json())


def test_default_approval_legacy_and_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    """The default points at v0.7.0; legacy approvals still load explicitly."""
    assert Path("calibration/approvals/v0.7.0.json") == DEFAULT_APPROVALS_PATH
    assert not (ROOT / "calibration" / "approvals" / "v0.4.0.json").exists()
    monkeypatch.chdir(ROOT)
    assert load_approvals(DEFAULT_APPROVALS_PATH) == _load(APPROVAL)["approved_profile_ids"]
    assert resolve_profiles(["calib/audio-eq-tilt-75"], DEFAULT_APPROVALS_PATH) == [
        "calib/audio-eq-tilt-75"
    ]
    for version in ("v0.1.0", "v0.2.0", "v0.3.0", "v0.5.0", "v0.6.0"):
        path = ROOT / "calibration" / "approvals" / f"{version}.json"
        assert load_approvals(path) == _load(path)["approved_profile_ids"]
    assert len(EFFECT_REGISTRY) == 68
    for name in (*NEW_VERDICTS, "audio_time_warp", "audio_reverb", "audio_phaser"):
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


def test_skill_documents_v070_slots_history_and_policy() -> None:
    """The skill lists the new audio options and keeps the earlier history."""
    text = " ".join(SKILL.read_text(encoding="utf-8").split())
    for needle in (
        EQ,
        EXPAND,
        ROOM,
        JOINT,
        "audio_eq_tilt` показан альбомом `1978`",
        "audio_stereo_expand` — альбом `1983`",
        "audio_room_reverb` — альбом `1986`",
        "both_fingerprints_broken=false",
        "pass судьи не блокирует",
        "default approval v0.7.0",
        "1080x1920",
        "верхний предел",
        EQ_VERDICT,
        EXPAND_VERDICT,
        ROOM_VERDICT,
        RULE,
    ):
        assert needle in text, needle
    for banned in ("audio_replace", "audio_noise", "edge_detect"):
        assert banned in text
    assert "/home/" not in text and ".mp4" not in text
