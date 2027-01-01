"""Committed v0.7.0 families, slots, profiles and evidence consistency."""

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
from video_uniq_engine.render.profile_family_v070 import (
    V070_FAMILIES,
    V070_PROFILE_BLUEPRINTS,
)

ROOT = Path(__file__).resolve().parents[3]
SUMMARY = ROOT / "calibration" / "reports" / "v0.7.0" / "summary.json"
EVIDENCE = ROOT / "calibration" / "reports" / "v0.7.0" / "evidence.json"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.7.0.json"
V050_APPROVAL = ROOT / "calibration" / "approvals" / "v0.5.0.json"
V060_APPROVAL = ROOT / "calibration" / "approvals" / "v0.6.0.json"
EQ = "family/audio-eq-tilt"
EXPAND = "family/audio-stereo-expand"
ROOM = "family/audio-room-reverb"
JOINT = "family/audio-chorus-flanger-compression-modulation-quiet-bed"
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


def _range(params: dict[str, Any], prefix: str) -> tuple[Any, Any]:
    return params[f"{prefix}_min"], params[f"{prefix}_max"]


def test_v070_families_are_merged_and_counted() -> None:
    """The four v0.7.0 families join FAMILIES without changing the public API."""
    validate_families()
    ids = {family.id for family in V070_FAMILIES}
    assert ids == {EQ, EXPAND, ROOM, JOINT}
    assert ids <= {family.id for family in FAMILIES}
    approved = [family for family in FAMILIES if family.status == "approved"]
    assert len(approved) == 21 + 3 + 1 + 4 == 29
    for family in V070_FAMILIES:
        assert (family.status, family.budget) == ("approved", 0.0)
        assert family.evidence == "calibration/reports/v0.7.0/evidence.json"
        assert family.description


def test_new_effect_ranges_end_at_the_strong_album() -> None:
    """Each approved range starts at the engine minimum and ends at strong."""
    tilt = _params(EQ)["audio_eq_tilt"]
    assert _range(tilt, "audio_eq_tilt_tilt_db") == (-6.0, 6.0)
    assert _range(tilt, "audio_eq_tilt_pivot_hz") == (1000.0, 1000.0)
    assert _range(tilt, "audio_eq_tilt_mix") == (0.1, 1.0)
    expand = _params(EXPAND)["audio_stereo_expand"]
    assert _range(expand, "audio_stereo_expand_width") == (0.0, 0.6)
    assert _range(expand, "audio_stereo_expand_mix") == (0.1, 0.5)
    room = _params(ROOM)["audio_room_reverb"]
    assert _range(room, "audio_room_reverb_decay") == (0.1, 0.6)
    assert _range(room, "audio_room_reverb_pre_delay_ms") == (45.0, 45.0)
    assert _range(room, "audio_room_reverb_mix") == (0.1, 0.4)
    for params in (tilt, expand, room):
        assert params[next(iter(params))] is True
        effect = next(iter(params))[: -len("_enabled")]
        assert params[f"{effect}_probability_min"] == 1.0
        assert params[f"{effect}_channel_skip_min"] == 0.0


def test_joint_audio_family_pins_all_five_approved_levers() -> None:
    """The joint family keeps strong audio trio, B weak and C at most 0.25."""
    params = _params(JOINT)
    assert set(params) == {
        "audio_chorus",
        "audio_flanger",
        "audio_compression",
        "audio_modulation",
        "audio_quiet_bed",
    }
    assert _range(params["audio_chorus"], "audio_chorus_depth") == (0.1, 0.6)
    assert _range(params["audio_chorus"], "audio_chorus_mix") == (0.1, 0.45)
    assert _range(params["audio_flanger"], "audio_flanger_depth") == (0.1, 0.6)
    assert _range(params["audio_flanger"], "audio_flanger_feedback") == (0.0, 0.5)
    assert _range(params["audio_compression"], "audio_compression_ratio") == (1.5, 5.0)
    assert _range(params["audio_compression"], "audio_compression_makeup_db") == (0.0, 4.0)
    modulation = params["audio_modulation"]
    assert _range(modulation, "audio_modulation_depth") == (0.2, 0.2)
    assert _range(modulation, "audio_modulation_rate") == (4.0, 4.0)
    assert _range(modulation, "audio_modulation_compression_ratio") == (2.5, 2.5)
    assert _range(params["audio_quiet_bed"], "audio_quiet_bed_level") == (0.10, 0.25)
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
    assert SLOT_OPTIONS["audio"][:9] == (
        "family/audio",
        "family/audio-rate",
        "family/audio-midrange-echo",
        "family/audio-modulation",
        "family/audio-quiet-bed",
        "family/audio-chorus",
        "family/audio-flanger",
        "family/audio-compression",
        "family/audio-modulation-quiet-bed",
    )
    assert SLOT_OPTIONS["audio"][9:] == (EQ, EXPAND, ROOM, JOINT)
    approved = {family.id for family in FAMILIES if family.status == "approved"}
    for slot in CHANNEL_SLOTS:
        options = SLOT_OPTIONS[slot]
        assert len(set(options)) == len(options)
        assert set(options) <= approved
    assert assemble_channel_profile("v070-audio") == assemble_channel_profile("v070-audio")


def test_profiles_keep_the_32_ids_and_cover_every_family() -> None:
    """The 32 frozen profile ids stay and eight new profiles cover the additions."""
    summary = _load(SUMMARY)
    profiles = {entry["profile_id"]: entry for entry in summary["profiles"]}
    assert len(profiles) == 40 == 32 + len(V070_PROFILE_BLUEPRINTS)
    for approval_path in (V050_APPROVAL, V060_APPROVAL):
        assert set(_load(approval_path)["approved_profile_ids"]) <= set(profiles)
    new_ids = set(V070_PROFILE_BLUEPRINTS)
    assert new_ids <= set(profiles)
    approved = {family.id for family in FAMILIES if family.status == "approved"}
    covered = {family_id for entry in profiles.values() for family_id in entry["family_ids"]}
    assert covered == approved


def test_combined_profiles_are_non_overlay_and_in_bounds() -> None:
    """Every new profile stays non-overlay, asset-free and inside its ranges."""
    summary = _load(SUMMARY)
    new_ids = set(V070_PROFILE_BLUEPRINTS)
    for entry in summary["profiles"]:
        if entry["profile_id"] not in new_ids:
            continue
        assert [effect["name"] for effect in entry["effects"]].count("overlay") == 0
        for effect in entry["effects"]:
            assert effect["params"].get("pip_require_asset", False) is False
        for family_id in entry["family_ids"]:
            family_effects = _params(family_id)
            for effect in entry["effects"]:
                if effect["name"] not in family_effects:
                    continue
                for key, value in family_effects[effect["name"]].items():
                    if key.endswith("_min"):
                        assert effect["params"][key] >= value
                    elif key.endswith("_max"):
                        assert effect["params"][key] <= value
                    else:
                        assert effect["params"][key] == value
        if entry["kind"] == "combined":
            assert entry["slots"] == {"video": "microgeometry", "audio": "audio"}
    joint = next(
        entry
        for entry in summary["profiles"]
        if entry["profile_id"]
        == "calib/combo-cascade-audio-chorus-flanger-compression-modulation-quiet-bed"
    )
    assert joint["family_ids"] == [VIDEO, JOINT]
    names = {effect["name"] for effect in joint["effects"]}
    assert {"audio_chorus", "audio_flanger", "audio_compression"} <= names
    assert {"audio_modulation", "audio_quiet_bed"} <= names
    assert "edge_detect" not in names


def test_evidence_and_summary_are_consistent() -> None:
    """Summary, evidence and approval agree on ids, ranges and counts."""
    summary, evidence, approval = _load(SUMMARY), _load(EVIDENCE), _load(APPROVAL)
    approved = sorted(family.id for family in FAMILIES if family.status == "approved")
    assert summary["version"] == evidence["version"] == "v0.7.0"
    assert summary["evidence"] == "calibration/reports/v0.7.0/evidence.json"
    assert {entry["id"] for entry in summary["families"]} == set(approved)
    assert evidence["approved_family_count"] == len(approved) == 29
    assert summary["slots"] == {slot: list(SLOT_OPTIONS[slot]) for slot in CHANNEL_SLOTS}
    assert summary["visual_approval"] == evidence["visual_approval"]
    assert summary["combo"] == evidence["combo"]
    assert evidence["profiles"] == [
        {
            "profile_id": entry["profile_id"],
            "kind": entry["kind"],
            "family_id": entry["family_id"],
            "recipe_version": entry["recipe_version"],
        }
        for entry in summary["profiles"]
    ]
    assert {item["profile_id"] for item in evidence["profiles"]} == set(
        approval["approved_profile_ids"]
    )
    assert set(evidence["non_overlay_profile_ids"]) == {
        entry["profile_id"]
        for entry in summary["profiles"]
        if not any(effect["name"] == "overlay" for effect in entry["effects"])
    }
    for family_id in (EQ, EXPAND, ROOM, JOINT):
        summary_family = next(item for item in summary["families"] if item["id"] == family_id)
        assert (
            summary_family["effects"] == json.loads(_family(family_id).model_dump_json())["effects"]
        )


def test_rejected_effects_are_absent_from_families_and_slots() -> None:
    """Rejected levers never reach families, slots or approved profiles."""
    names = {effect.name for family in FAMILIES for effect in family.effects}
    assert names.isdisjoint(FORBIDDEN)
    assert set(SLOT_OPTIONS["audio"]).isdisjoint(FORBIDDEN)
    assert all(effect.name != "audio_time_warp" for family in FAMILIES for effect in family.effects)
    for family in V070_FAMILIES:
        assert {effect.name for effect in family.effects}.isdisjoint(FORBIDDEN)
    assert len(EFFECT_REGISTRY) == 68
    for name in ("audio_eq_tilt", "audio_stereo_expand", "audio_room_reverb"):
        assert name in EFFECT_REGISTRY
    assert generate_profile("calib/audio-eq-tilt-75").effects
