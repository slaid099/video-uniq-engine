"""Committed v0.6.0 families, slots, profiles and evidence consistency."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.render.channel_profiles import (
    CHANNEL_SLOTS,
    SLOT_OPTIONS,
    assemble_channel_profile,
)
from video_uniq_engine.render.profile_families import generate_profile, validate_families
from video_uniq_engine.render.profile_family_data import FAMILIES
from video_uniq_engine.render.profile_family_v060 import (
    V060_FAMILIES,
    V060_PROFILE_BLUEPRINTS,
)
from video_uniq_engine.render.profile_family_v070 import V070_FAMILIES
from video_uniq_engine.render.profiles import build_profile

ROOT = Path(__file__).resolve().parents[3]
SUMMARY = ROOT / "calibration" / "reports" / "v0.6.0" / "summary.json"
EVIDENCE = ROOT / "calibration" / "reports" / "v0.6.0" / "evidence.json"
V050_SUMMARY = ROOT / "calibration" / "reports" / "v0.5.0" / "summary.json"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.6.0.json"
CHORUS = "family/audio-chorus"
FLANGER = "family/audio-flanger"
COMPRESSION = "family/audio-compression"
JOINT = "family/audio-modulation-quiet-bed"
VIDEO = "family/cascade-all-no-edge"
FORBIDDEN = {
    "audio_time_warp",
    "edge_detect",
    "audio_replace",
    "audio_noise",
    "noise_main",
    "noise_dust",
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _family(family_id: str) -> Any:
    return next(family for family in FAMILIES if family.id == family_id)


def _params(family_id: str) -> dict[str, dict[str, Any]]:
    return {effect.name: dict(effect.params) for effect in _family(family_id).effects}


def _family_effect(family_id: str, effect_name: str) -> dict[str, Any]:
    return _params(family_id)[effect_name]


def _range(params: dict[str, Any], prefix: str) -> tuple[Any, Any]:
    return params[f"{prefix}_min"], params[f"{prefix}_max"]


def test_v060_families_are_merged_and_counted() -> None:
    """The four v0.6.0 families join FAMILIES without changing the public API."""
    validate_families()
    v060_ids = {family.id for family in V060_FAMILIES}
    assert v060_ids == {CHORUS, FLANGER, COMPRESSION, JOINT}
    assert v060_ids <= {family.id for family in FAMILIES}
    assert len(V060_FAMILIES) == 4
    approved = [family for family in FAMILIES if family.status == "approved"]
    assert len(approved) == 21 + 3 + 1 + 4 == 29
    for family in V060_FAMILIES:
        assert (family.status, family.budget) == ("approved", 0.0)
        assert family.evidence == "calibration/reports/v0.6.0/evidence.json"
        assert family.description


def test_new_family_ranges_honor_verdict_bounds() -> None:
    """Strength ranges start at the engine minimum and end at the strong album."""
    chorus = _params(CHORUS)["audio_chorus"]
    assert _range(chorus, "audio_chorus_depth") == (0.1, 0.6)
    assert _range(chorus, "audio_chorus_mix") == (0.1, 0.45)
    assert _range(chorus, "audio_chorus_rate") == (1.0, 1.0)
    assert _range(chorus, "audio_chorus_delay_ms") == (15.0, 15.0)
    flanger = _params(FLANGER)["audio_flanger"]
    assert _range(flanger, "audio_flanger_depth") == (0.1, 0.6)
    assert _range(flanger, "audio_flanger_feedback") == (0.0, 0.5)
    assert _range(flanger, "audio_flanger_mix") == (0.1, 0.45)
    assert _range(flanger, "audio_flanger_rate") == (0.5, 0.5)
    assert _range(flanger, "audio_flanger_delay_ms") == (3.0, 3.0)
    compression = _params(COMPRESSION)["audio_compression"]
    assert _range(compression, "audio_compression_threshold_db") == (-24.0, -5.0)
    assert _range(compression, "audio_compression_ratio") == (1.5, 5.0)
    assert _range(compression, "audio_compression_attack_ms") == (5.0, 50.0)
    assert _range(compression, "audio_compression_release_ms") == (60.0, 400.0)
    assert _range(compression, "audio_compression_makeup_db") == (0.0, 4.0)
    for params in (chorus, flanger, compression):
        assert all(value not in (None, "") for value in params.values())
        assert next(iter(params)).endswith("_enabled")


def test_joint_audio_family_pins_weak_b_and_c_range() -> None:
    """The joint family fixes B weak and allows C only down to the strong mix."""
    params = _params(JOINT)
    modulation = params["audio_modulation"]
    assert _range(modulation, "audio_modulation_depth") == (0.2, 0.2)
    assert _range(modulation, "audio_modulation_rate") == (4.0, 4.0)
    assert _range(modulation, "audio_modulation_echo_decay") == (0.1, 0.1)
    assert _range(modulation, "audio_modulation_reverb_room") == (0.15, 0.15)
    assert _range(modulation, "audio_modulation_compression_ratio") == (2.5, 2.5)
    bed = params["audio_quiet_bed"]
    assert _range(bed, "audio_quiet_bed_level") == (0.10, 0.25)
    assert JOINT in SLOT_OPTIONS["audio"]


def test_slot_options_append_only_approved_audio_options() -> None:
    """Existing options keep their order; new approved families append to audio."""
    assert CHANNEL_SLOTS == (
        "color",
        "grain",
        "microgeometry",
        "overlay",
        "audio",
        "segment_speed",
        "speed",
        "frame_repeat",
        "encoding",
    )
    assert SLOT_OPTIONS["audio"][:5] == (
        "family/audio",
        "family/audio-rate",
        "family/audio-midrange-echo",
        "family/audio-modulation",
        "family/audio-quiet-bed",
    )
    assert SLOT_OPTIONS["audio"][5:9] == (CHORUS, FLANGER, COMPRESSION, JOINT)
    approved = {family.id for family in FAMILIES if family.status == "approved"}
    for slot in CHANNEL_SLOTS:
        options = SLOT_OPTIONS[slot]
        assert len(set(options)) == len(options)
        assert set(options) <= approved
    assert assemble_channel_profile("v060-audio").id == "channel/v060-audio"
    assert assemble_channel_profile("v060-audio") == assemble_channel_profile("v060-audio")


def test_profiles_keep_v050_and_add_combined_coverage() -> None:
    """24 frozen profiles stay byte-identical in composition and 8 are added."""
    summary, v050 = _load(SUMMARY), _load(V050_SUMMARY)
    profiles = {entry["profile_id"]: entry for entry in summary["profiles"]}
    assert len(profiles) == 32 == 24 + len(V060_PROFILE_BLUEPRINTS)
    for old in v050["profiles"]:
        entry = profiles[old["profile_id"]]
        assert entry["recipe_version"] == old["recipe_version"]
        assert entry["effects"] == old["effects"]
    new_ids = set(V060_PROFILE_BLUEPRINTS)
    assert new_ids <= set(profiles)
    for family_id in (CHORUS, FLANGER, COMPRESSION, JOINT):
        assert any(family_id in entry["family_ids"] for entry in profiles.values())
        assert any(
            entry["kind"] == "combined" and family_id in entry["family_ids"]
            for entry in profiles.values()
        )
    joint_combo = profiles["calib/combo-cascade-audio-modulation-quiet-bed"]
    assert joint_combo["family_ids"] == [VIDEO, JOINT]
    approved = {family.id for family in FAMILIES if family.status == "approved"}
    covered = {family_id for entry in profiles.values() for family_id in entry["family_ids"]}
    assert covered == approved - {family.id for family in V070_FAMILIES}


def test_combined_profiles_are_non_overlay_and_in_bounds() -> None:
    """Every new profile stays non-overlay and inside its family ranges."""
    summary = _load(SUMMARY)
    new_ids = set(V060_PROFILE_BLUEPRINTS)
    for entry in summary["profiles"]:
        if entry["profile_id"] not in new_ids:
            continue
        names = {effect["name"] for effect in entry["effects"]}
        assert "overlay" not in names
        for effect in entry["effects"]:
            assert effect["params"].get("pip_require_asset", False) is False
        for family_id in entry["family_ids"]:
            family_effects = _params(family_id)
            for effect in entry["effects"]:
                if effect["name"] not in family_effects:
                    continue
                family_params = family_effects[effect["name"]]
                for key, value in family_params.items():
                    if key.endswith("_min"):
                        assert effect["params"][key] >= value
                    elif key.endswith("_max"):
                        assert effect["params"][key] <= value
                    else:
                        assert effect["params"][key] == value
    summary = _load(SUMMARY)
    joint_entry = next(
        entry
        for entry in summary["profiles"]
        if entry["profile_id"] == "calib/combo-cascade-audio-modulation-quiet-bed"
    )
    assert joint_entry["kind"] == "combined"
    assert joint_entry["slots"] == {"video": "microgeometry", "audio": "audio"}
    bed = next(effect for effect in joint_entry["effects"] if effect["name"] == "audio_quiet_bed")
    assert _range(bed["params"], "audio_quiet_bed_level")[1] <= 0.25


def test_rejected_and_forbidden_effects_are_absent() -> None:
    """Rejected levers never reach families, slots or approved profiles."""
    names = {effect.name for family in FAMILIES for effect in family.effects}
    assert names.isdisjoint(FORBIDDEN)
    assert set(SLOT_OPTIONS["audio"]).isdisjoint(FORBIDDEN)
    summary = _load(SUMMARY)
    approved_family_ids = {entry["id"] for entry in summary["families"]}
    assert approved_family_ids.isdisjoint(FORBIDDEN)
    assert all(effect.name != "audio_time_warp" for family in FAMILIES for effect in family.effects)
    for family in V060_FAMILIES:
        effect_names = {effect.name for effect in family.effects}
        assert effect_names.isdisjoint(FORBIDDEN)
    assert build_profile("calib/audio-chorus-71", _family(CHORUS).effects).effects
    assert generate_profile("calib/audio-chorus-71").effects
    assert len(EFFECT_REGISTRY) == 68
    for name in ("audio_chorus", "audio_flanger", "audio_compression"):
        assert name in EFFECT_REGISTRY


def test_evidence_and_summary_are_consistent() -> None:
    """Evidence, summary and approval agree on ids, ranges and counts."""
    summary, evidence, approval = _load(SUMMARY), _load(EVIDENCE), _load(APPROVAL)
    approved = sorted(entry["id"] for entry in summary["families"])
    assert summary["version"] == evidence["version"] == "v0.6.0"
    assert summary["evidence"] == "calibration/reports/v0.6.0/evidence.json"
    assert {entry["id"] for entry in summary["families"]} == set(approved)
    assert evidence["approved_family_count"] == len(approved) == 25
    assert summary["slots"] == {
        slot: list(SLOT_OPTIONS[slot][: len(options)]) for slot, options in summary["slots"].items()
    }
    assert evidence["frame_format"] == summary["frame_format"]
    assert evidence["judge_version"] == summary["external"]["content_id_judge_version"]
    assert evidence["both_fingerprints_broken"] is False
    assert evidence["combo"]["passed"] == 0 and evidence["combo"]["failed"] == 40
    assert {item["profile_id"] for item in evidence["profiles"]} == set(
        approval["approved_profile_ids"]
    )
    assert set(evidence["non_overlay_profile_ids"]) == {
        entry["profile_id"]
        for entry in summary["profiles"]
        if not any(effect["name"] == "overlay" for effect in entry["effects"])
    }
    for family_id in (CHORUS, FLANGER, COMPRESSION, JOINT):
        summary_family = next(item for item in summary["families"] if item["id"] == family_id)
        expected_family = json.loads(_family(family_id).model_dump_json())
        assert summary_family["effects"] == expected_family["effects"]
