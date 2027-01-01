"""Committed v0.5.0 admission: approval, levers, ranges, slots and evidence."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.baseline_common import (
    DEFAULT_APPROVALS_PATH,
    load_approvals,
    resolve_profiles,
)
from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.render.channel_profiles import SLOT_OPTIONS
from video_uniq_engine.render.profile_family_data import FAMILIES

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "calibration" / "reports" / "v0.5.0"
SUMMARY_JSON = REPORTS / "summary.json"
SUMMARY_MD = REPORTS / "summary.md"
EVIDENCE_JSON = REPORTS / "evidence.json"
EVIDENCE_MD = REPORTS / "evidence.md"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.5.0.json"
SKILL = ROOT / ".opencode" / "skills" / "effect-admission" / "SKILL.md"
VIDEO = "family/cascade-all-no-edge"
MODULATION = "family/audio-modulation"
QUIET_BED = "family/audio-quiet-bed"
A_VERDICT = "Текущий эффект отклоняю целиком. Давай следующее."
B_VERDICT = "Одобряю самый слабый."
C_VERDICT = "Одобряю самый сильный."
FORBIDDEN = (
    "/home/",
    "/tmp/",
    ".mp4",
    "base64",
    "@",
    "score",
    "threshold",
    "similarity",
    "ssim",
    "psnr",
    "vmaf",
    "face_preservation",
    "face_crop",
)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _approval() -> dict[str, Any]:
    return _load(APPROVAL)


def _visual() -> dict[str, Any]:
    return _approval()["visual_approval"]


def _family(family_id: str) -> Any:
    return next(family for family in FAMILIES if family.id == family_id)


def _params(family_id: str) -> dict[str, dict[str, Any]]:
    return {effect.name: dict(effect.params) for effect in _family(family_id).effects}


def assert_no_tokens(path: Path, tokens: tuple[str, ...] = FORBIDDEN) -> None:
    text = path.read_text(encoding="utf-8").lower()
    for token in tokens:
        assert token not in text, (path.name, token)


def test_approval_hashes_reports_and_lists_all_ids() -> None:
    """The record hashes both reports and names every approved family and profile."""
    record, summary = _approval(), _load(SUMMARY_JSON)
    assert (record["schema_version"], record["version"], record["status"]) == (
        1,
        "v0.5.0",
        "approved",
    )
    assert (record["approver"], record["date"]) == ("user", "2026-12-30")
    assert record["confirmation"]
    assert record["report"] == "calibration/reports/v0.5.0/summary.json"
    assert record["report_sha256"] == hashlib.sha256(SUMMARY_JSON.read_bytes()).hexdigest()
    assert record["report_markdown"] == "calibration/reports/v0.5.0/summary.md"
    assert record["report_markdown_sha256"] == hashlib.sha256(SUMMARY_MD.read_bytes()).hexdigest()
    approved = sorted(family.id for family in FAMILIES if family.status == "approved")
    frozen_families = sorted(entry["id"] for entry in _load(SUMMARY_JSON)["families"])
    assert len(frozen_families) == 21
    assert record["approved_family_ids"] == frozen_families
    assert set(frozen_families) <= set(approved)
    assert record["approved_profile_ids"] == sorted(
        entry["profile_id"] for entry in summary["profiles"]
    )
    evidence = _load(EVIDENCE_JSON)
    assert {item["profile_id"] for item in evidence["profiles"]} == set(
        record["approved_profile_ids"]
    )
    assert evidence["approved_family_count"] == len(record["approved_family_ids"])
    for path in (APPROVAL, EVIDENCE_JSON, EVIDENCE_MD, SUMMARY_MD):
        assert_no_tokens(path)


def test_visual_approval_keeps_verbatim_verdicts_and_range_rule() -> None:
    """A/B/C verdicts are exact and the frame stays 9:16 with the upper-bound rule."""
    visual = _visual()
    assert visual["date"] == "2026-12-30"
    for quote in (A_VERDICT, B_VERDICT, C_VERDICT):
        assert quote in visual["messages"]
    assert (
        visual["range_semantics"]
        == _load(SUMMARY_JSON)["range_semantics"]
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
    """The cascade carries every approved effect and its four upper bounds."""
    video, params = _visual()["video"], _params(VIDEO)
    assert (video["cascade"], video["shown"], video["verdict"]) == (
        "cascade-all-no-edge",
        True,
        "Одобряю.",
    )
    assert video["case_file"] == "calibration/cases/v0.5.0/video-album.json"
    assert set(video["effects"]) == set(params) and "edge_detect" not in video["effects"]
    assert params["brightness"]["brightness_max"] == 1.18
    assert params["rotate"] == {"rotate_min": 4.0, "rotate_max": 4.0}
    assert params["rotation_wobble"]["rotation_wobble_depth_min"] == 2.0
    assert params["rotation_wobble"]["rotation_wobble_depth_max"] == 2.0
    pip = params["pip_composite"]
    assert pip["pip_composite_mode"] == "self_blur" and pip["pip_require_asset"] is False
    assert pip["pip_self_blur_scale_min"] == pip["pip_self_blur_scale_max"] == 0.85
    assert (pip["pip_self_blur_zoom_min"], pip["pip_self_blur_zoom_max"]) == (1.3, 1.3)
    assert (pip["pip_self_blur_blur_sigma_min"], pip["pip_self_blur_blur_sigma_max"]) == (
        50.0,
        50.0,
    )
    assert video["accepted"]["rotate_min"] == 4.0
    assert video["accepted"]["rotation_wobble_depth_min"] == 2.0
    assert video["accepted"]["pip_self_blur_zoom_min"] == 1.3
    assert video["accepted"]["pip_self_blur_blur_sigma_min"] == 50.0
    assert video["upper_bound"]["brightness"] == 1.18
    assert video["upper_bound"]["rotate"] == 4.0
    assert video["upper_bound"]["rotation_wobble"] == 2.0
    edge = video["edge_detect"]
    assert (edge["status"], edge["scope"], edge["shown_before_reject"]) == (
        "rejected",
        "wholly",
        True,
    )


def test_audio_levers_record_all_three_outcomes() -> None:
    """A is rejected wholly; B is weak only; C is the strong 25% mix."""
    visual = _visual()
    levers = {lever["lever"]: lever for lever in visual["audio_levers"]}
    assert sorted(levers) == ["A", "B", "C"]
    a = levers["A"]
    assert (a["effect"], a["status"], a["scope"], a["verdict"]) == (
        "audio_time_warp",
        "rejected",
        "wholly",
        A_VERDICT,
    )
    assert a["values_shown"] == [1.0, 0.25, 0.5, 0.8] and a["shown_before_reject"] is True
    assert (a["pr"], a["pr_state"], a["issue"], a["issue_state"]) == (124, "closed", 116, "closed")
    b = levers["B"]
    assert (b["effect"], b["status"], b["approved_strength"], b["upper_bound"]) == (
        "audio_modulation",
        "approved",
        "weak",
        "weak",
    )
    assert b["verdict"] == B_VERDICT
    assert b["values"] == {
        "depth": 0.2,
        "rate_hz": 4.0,
        "echo_decay": 0.1,
        "reverb_room": 0.15,
        "compression_ratio": 2.5,
    }
    maxima = {k.split("_")[-2]: v for k, v in b["accepted"].items() if k.endswith("_max")}
    assert maxima == {"depth": 0.2, "rate": 4.0, "decay": 0.1, "room": 0.15, "ratio": 2.5}
    assert b["probe_status"] == "no_candidate" and (b["pr"], b["pr_state"]) == (127, "merged")
    c = levers["C"]
    assert (c["effect"], c["status"], c["approved_strength"], c["upper_bound"]) == (
        "audio_quiet_bed",
        "approved",
        "strong",
        {"audio_quiet_bed_level": 0.25},
    )
    assert c["verdict"] == C_VERDICT
    assert [value["level"] for value in c["values_shown"]] == [0.1, 0.175, 0.25]
    assert c["accepted"] == {
        "audio_quiet_bed_level_min": 0.1,
        "audio_quiet_bed_level_max": 0.25,
    }
    assert (c["pr"], c["pr_state"]) == (128, "merged")
    assert visual["audio"]["lever"] == "C"
    assert visual["audio"]["values"]["audio_quiet_bed_level"] == 0.25


def test_family_ranges_span_engine_min_to_approved_maximum() -> None:
    """The cascade is pinned to album values; audio levers keep their ranges."""
    frozen = {entry["id"] for entry in _load(SUMMARY_JSON)["families"]}
    approved = {family.id for family in FAMILIES if family.status == "approved"}
    assert len(frozen) == 21 and frozen <= approved
    assert {family.status for family in FAMILIES} == {"approved"}
    params = _params(VIDEO)
    assert (params["brightness"]["brightness_min"], params["brightness"]["brightness_max"]) == (
        1.18,
        1.18,
    )
    assert params["rotate"] == {"rotate_min": 4.0, "rotate_max": 4.0}
    assert params["rotation_wobble"]["rotation_wobble_depth_min"] == 2.0
    assert params["rotation_wobble"]["rotation_wobble_depth_max"] == 2.0
    expected = {
        "audio_modulation_depth": (0.1, 0.2),
        "audio_modulation_rate": (0.5, 4.0),
        "audio_modulation_echo_decay": (0.0, 0.1),
        "audio_modulation_reverb_room": (0.0, 0.15),
        "audio_modulation_compression_ratio": (2.0, 2.5),
    }
    modulation = _params(MODULATION)["audio_modulation"]
    for prefix, (low, high) in expected.items():
        assert (modulation[f"{prefix}_min"], modulation[f"{prefix}_max"]) == (low, high)
    assert modulation["audio_modulation_probability_min"] == 1.0
    assert modulation["audio_modulation_channel_skip_max"] == 0.0
    bed = _params(QUIET_BED)["audio_quiet_bed"]
    assert (bed["audio_quiet_bed_level_min"], bed["audio_quiet_bed_level_max"]) == (0.10, 0.25)
    for family in FAMILIES:
        assert family.evidence.startswith("calibration/reports/")
        assert family.budget >= 0.0 and family.effects


def test_slots_families_and_approval_exclude_rejected_effects() -> None:
    """Only approved families sit in slots; rejected levers never appear."""
    approved = {family.id for family in FAMILIES if family.status == "approved"}
    options = {option for values in SLOT_OPTIONS.values() for option in values}
    assert options <= approved
    assert SLOT_OPTIONS["microgeometry"][-1] == VIDEO
    assert SLOT_OPTIONS["audio"][:5] == (
        "family/audio",
        "family/audio-rate",
        "family/audio-midrange-echo",
        MODULATION,
        QUIET_BED,
    )
    summary = _load(SUMMARY_JSON)
    assert summary["slots"] == {
        slot: list(SLOT_OPTIONS[slot][: len(options)]) for slot, options in summary["slots"].items()
    }
    frozen_families = {entry["id"] for entry in summary["families"]}
    assert len(frozen_families) == 21 and frozen_families <= approved
    names = {effect.name for family in FAMILIES for effect in family.effects}
    for effect in ("audio_time_warp", "edge_detect", "audio_replace", "audio_noise"):
        assert effect not in names and effect not in options
        assert not any(effect in option for option in options)
    assert all(effect.name != "audio_time_warp" for family in FAMILIES for effect in family.effects)


def test_default_approvals_catalog_and_skill_keep_v050_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The default moved to v0.7.0; the v0.5.0 record still loads explicitly."""
    assert Path("calibration/approvals/v0.7.0.json") == DEFAULT_APPROVALS_PATH
    assert not (ROOT / "calibration" / "approvals" / "v0.4.0.json").exists()
    monkeypatch.chdir(ROOT)
    v050 = ROOT / "calibration" / "approvals" / "v0.5.0.json"
    assert load_approvals(v050) == _load(v050)["approved_profile_ids"]
    assert resolve_profiles(["calib/rotate-18"], v050) == ["calib/rotate-18"]
    assert (
        load_approvals(DEFAULT_APPROVALS_PATH)
        == _load(DEFAULT_APPROVALS_PATH)["approved_profile_ids"]
    )
    for version in ("v0.1.0", "v0.2.0", "v0.3.0"):
        path = ROOT / "calibration" / "approvals" / f"{version}.json"
        assert load_approvals(path) == _load(path)["approved_profile_ids"]
    assert len(EFFECT_REGISTRY) >= 62
    for name in ("audio_time_warp", "audio_quiet_bed", "audio_modulation"):
        assert name in EFFECT_REGISTRY
    text = " ".join(SKILL.read_text(encoding="utf-8").split())
    for needle in (
        "cascade-all-no-edge",
        "audio-modulation",
        "audio-quiet-bed",
        "audio_time_warp",
        "PR #124 закрыт",
        "PR #127 merged",
        "1d50967",
        "both_fingerprints_broken=false",
        "pass судьи не блокирует",
        "v0.5.0",
        "1080x1920",
        "верхний предел",
    ):
        assert needle in text, needle


def test_summary_keeps_relative_paths_and_no_media() -> None:
    """Summary JSON/MD carry no absolute paths, media or account markers."""
    for path in (SUMMARY_JSON, SUMMARY_MD):
        text = path.read_text(encoding="utf-8").lower()
        for token in ("/home/", "/tmp/", ".mp4", "base64", "@"):
            assert token not in text, (path.name, token)
