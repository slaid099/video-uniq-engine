"""Committed v0.5.0 profiles and size checks for the approved levers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.render.profile_family_data import FAMILIES
from video_uniq_engine.render.profiles import (
    build_profile,
    generate_profile,
    recipe_version,
    resolve_profile,
)
from video_uniq_engine.schemas.job.models import ProfileEffect

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "calibration" / "reports" / "v0.5.0"
SUMMARY_JSON = REPORTS / "summary.json"
EVIDENCE_JSON = REPORTS / "evidence.json"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.5.0.json"
VIDEO = "family/cascade-all-no-edge"
MODULATION = "family/audio-modulation"
QUIET_BED = "family/audio-quiet-bed"

# Approved combined audio values, duplicated here on purpose: they must not be
# read back from summary.json or the approval record, otherwise the same drift
# could update the report and still pass the check.
B_WEAK_MODULATION = {
    "audio_modulation_enabled": True,
    "audio_modulation_probability_min": 1.0,
    "audio_modulation_probability_max": 1.0,
    "audio_modulation_channel_skip_min": 0.0,
    "audio_modulation_channel_skip_max": 0.0,
    "audio_modulation_depth_min": 0.2,
    "audio_modulation_depth_max": 0.2,
    "audio_modulation_rate_min": 4.0,
    "audio_modulation_rate_max": 4.0,
    "audio_modulation_echo_decay_min": 0.1,
    "audio_modulation_echo_decay_max": 0.1,
    "audio_modulation_reverb_room_min": 0.15,
    "audio_modulation_reverb_room_max": 0.15,
    "audio_modulation_compression_ratio_min": 2.5,
    "audio_modulation_compression_ratio_max": 2.5,
}
C_QUIET_BED_LEVEL = 0.25


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _family(family_id: str) -> Any:
    return next(family for family in FAMILIES if family.id == family_id)


def _params(family_id: str) -> dict[str, dict[str, Any]]:
    return {effect.name: dict(effect.params) for effect in _family(family_id).effects}


def test_profiles_cover_every_family_and_stay_inside_bounds() -> None:
    """Family profiles regenerate deterministically and sample inside the bounds."""
    entries = _load(SUMMARY_JSON)["profiles"]
    family_entries = [entry for entry in entries if entry["kind"] == "family"]
    frozen_families = {entry["id"] for entry in _load(SUMMARY_JSON)["families"]}
    assert {entry["family_id"] for entry in family_entries} == frozen_families
    assert len(frozen_families) == 21
    assert frozen_families <= {family.id for family in FAMILIES}
    assert len([entry for entry in entries if entry["family_id"] == "family/overlay-max"]) >= 2
    for entry in family_entries:
        profile = generate_profile(entry["profile_id"])
        expected = _family(entry["family_id"])
        assert profile.id == entry["profile_id"]
        assert profile.recipe_version == recipe_version(profile.effects, profile.id)
        assert entry["recipe_version"] == recipe_version(profile.effects)
        assert [effect.name for effect in profile.effects] == [
            effect.name for effect in expected.effects
        ]
        for effect, shown in zip(profile.effects, expected.effects, strict=True):
            if effect.name not in ("brightness", "audio_modulation", "audio_quiet_bed"):
                continue
            for key, value in shown.params.items():
                if key.endswith("_min"):
                    high = shown.params[key[: -len("_min")] + "_max"]
                    assert (
                        value
                        <= effect.params[key]
                        <= effect.params[key[: -len("_min")] + "_max"]
                        <= high
                    )
    assert generate_profile("calib/rotate-18").effects[0].params["rotate_max"] <= 4.0
    assert (
        generate_profile("calib/rotation-wobble-31").effects[0].params["rotation_wobble_depth_max"]
        <= 2.0
    )


def test_all_approved_profiles_resolve_to_their_summary_recipe() -> None:
    """Every approved id resolves to the exact committed family and recipe."""
    approval = _load(APPROVAL)
    entries = {entry["profile_id"]: entry for entry in _load(SUMMARY_JSON)["profiles"]}
    assert set(approval["approved_profile_ids"]) == set(entries)
    assert len(entries) == 24
    assert len(approval["approved_family_ids"]) == 21
    for profile_id in approval["approved_profile_ids"]:
        entry = entries[profile_id]
        profile = resolve_profile(profile_id)
        assert profile.id == profile_id
        assert profile.recipe_version == recipe_version(profile.effects, profile.id)
        assert entry["recipe_version"] == recipe_version(profile.effects)
        assert [effect.model_dump(mode="json") for effect in profile.effects] == entry["effects"]
        assert generate_profile(profile_id) == profile
        assert generate_profile(profile_id, allow_candidates=True) == profile
    evidence = _load(EVIDENCE_JSON)
    assert [item["profile_id"] for item in evidence["profiles"]] == list(entries)
    assert evidence["approved_family_count"] == 21
    assert len(evidence["non_overlay_profile_ids"]) == 22
    for item in evidence["profiles"]:
        assert item["recipe_version"] == entries[item["profile_id"]]["recipe_version"]


def test_approved_ids_never_take_the_hash_family_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The explicit blueprint wins for every approved id, never the hash."""
    from video_uniq_engine.render import profile_families

    def fail(*_: object) -> int:
        raise AssertionError("hash family fallback used for an approved id")

    monkeypatch.setattr(profile_families, "_profile_hash", fail)
    for profile_id in _load(APPROVAL)["approved_profile_ids"]:
        assert resolve_profile(profile_id).id == profile_id


def test_cascade_profiles_use_the_album_pins() -> None:
    """The cascade and both combined profiles pin rotate/wobble/SELF-BLUR."""
    for profile_id in (
        "calib/cascade-all-no-edge-27",
        "calib/combo-cascade-audio-modulation",
        "calib/combo-cascade-audio-quiet-bed",
    ):
        params = {effect.name: effect.params for effect in resolve_profile(profile_id).effects}
        assert params["rotate"] == {"rotate_min": 4.0, "rotate_max": 4.0}
        assert params["rotation_wobble"]["rotation_wobble_depth_min"] == 2.0
        assert params["rotation_wobble"]["rotation_wobble_depth_max"] == 2.0
        pip = params["pip_composite"]
        assert pip["pip_composite_mode"] == "self_blur" and pip["pip_require_asset"] is False
        assert (pip["pip_self_blur_scale_min"], pip["pip_self_blur_scale_max"]) == (0.85, 0.85)
        assert (pip["pip_self_blur_zoom_min"], pip["pip_self_blur_zoom_max"]) == (1.3, 1.3)
        assert (pip["pip_self_blur_blur_sigma_min"], pip["pip_self_blur_blur_sigma_max"]) == (
            50.0,
            50.0,
        )
        assert params["brightness"]["brightness_max"] <= 1.18
        assert params["brightness"]["brightness_min"] == 1.18


def test_combined_profiles_pick_video_and_each_audio_lever() -> None:
    """Two combined profiles join the cascade with B weak and C <= 0.25."""
    approval = _load(APPROVAL)
    entries = _load(SUMMARY_JSON)["profiles"]
    combined = {entry["profile_id"]: entry for entry in entries if entry["kind"] == "combined"}
    assert set(combined) == {
        "calib/combo-cascade-audio-modulation",
        "calib/combo-cascade-audio-quiet-bed",
    }
    video_names = set(_params(VIDEO))
    for profile_id, audio_id in (
        ("calib/combo-cascade-audio-modulation", MODULATION),
        ("calib/combo-cascade-audio-quiet-bed", QUIET_BED),
    ):
        entry = combined[profile_id]
        profile = resolve_profile(profile_id)
        params = {effect.name: effect.params for effect in profile.effects}
        names = set(params)
        assert video_names <= names and set(_params(audio_id)) <= names
        assert entry["family_ids"] == [VIDEO, audio_id]
        assert entry["slots"] == {"video": "microgeometry", "audio": "audio"}
        if audio_id == MODULATION:
            assert params["audio_modulation"] == B_WEAK_MODULATION
        else:
            assert audio_id == QUIET_BED
            quiet_bed = params["audio_quiet_bed"]
            assert quiet_bed["audio_quiet_bed_enabled"] is True
            assert quiet_bed["audio_quiet_bed_probability_min"] == 1.0
            assert quiet_bed["audio_quiet_bed_probability_max"] == 1.0
            assert quiet_bed["audio_quiet_bed_level_min"] == C_QUIET_BED_LEVEL
            assert quiet_bed["audio_quiet_bed_level_max"] == C_QUIET_BED_LEVEL
            assert quiet_bed["audio_quiet_bed_level_min"] <= 0.25
            assert quiet_bed["audio_quiet_bed_level_max"] <= 0.25
        effects = tuple(
            ProfileEffect(name=effect["name"], params=effect["params"])
            for effect in entry["effects"]
        )
        rebuilt = build_profile(profile_id, effects, with_resolution_class=True)
        assert rebuilt.recipe_version == recipe_version(profile.effects, profile_id)
        assert rebuilt == profile
        assert entry["recipe_version"] == recipe_version(effects)
        assert "overlay" not in names
        assert all(effect.name != "overlay" for effect in profile.effects)
    assert set(approval["approved_profile_ids"]) >= set(combined)


def test_non_overlay_profiles_need_no_assets_or_manifest() -> None:
    """Every non-overlay approved profile carries no overlay effect."""
    entries = _load(SUMMARY_JSON)["profiles"]
    non_overlay = [
        entry
        for entry in entries
        if not any(effect["name"] == "overlay" for effect in entry["effects"])
    ]
    assert len(non_overlay) == 22
    for entry in non_overlay:
        profile = resolve_profile(entry["profile_id"])
        assert all(effect.name != "overlay" for effect in profile.effects)
        assert entry["family_id"] != "family/overlay-max"


def test_combo_facts_are_honest_and_pass_is_not_required() -> None:
    """Combo counts match the report; a non-pass result does not block admission."""
    combo, report = _load(APPROVAL)["combo"], _load(REPORTS / "combo.json")
    assert combo["case_file"] == "calibration/cases/v0.5.0/combo.json"
    assert combo["judge_version"] == report["judge_version"] == "2026-12-21.1"
    assert combo["comparisons"] == report["totals"]["comparisons"] == 16
    assert combo["passed"] == report["totals"]["passed"]
    assert combo["failed"] == report["totals"]["failed"]
    assert combo["both_broken"] == report["totals"]["both_broken"]
    assert combo["both_fingerprints_broken"] == report["both_fingerprints_broken"]
    assert combo["judge_passed"] is (combo["passed"] > 0)
    assert (combo["judge_errors"], combo["unverified"]) == (0, 0)
    assert _load(SUMMARY_JSON)["combo"] == combo


def test_evidence_references_merged_reports_and_rejects_a() -> None:
    """Evidence links each merged report and records A as rejected by fact."""
    evidence = _load(EVIDENCE_JSON)
    assert (evidence["version"], evidence["split"], evidence["judge_version"]) == (
        "v0.5.0",
        "tune",
        "2026-12-21.1",
    )
    for name in (
        "probe_video",
        "video_album",
        "probe_audio",
        "audio_quiet_bed",
        "audio_modulation",
        "combo",
    ):
        path = evidence["reports"][name]
        assert path.startswith("calibration/reports/v0.5.0/") and (ROOT / path).is_file()
    assert "audio-album.json" not in json.dumps(evidence["reports"])
    assert (evidence["closed_audio_album"]["issue"], evidence["closed_audio_album"]["state"]) == (
        116,
        "closed",
    )
    summary = _load(SUMMARY_JSON)
    assert summary["evidence"] == "calibration/reports/v0.5.0/evidence.json"
    assert summary["audio_levers"] == evidence["audio_levers"]
    assert summary["visual_approval"]["video"] == evidence["video"]
    assert summary["visual_approval"]["audio"] == evidence["audio"]
    assert summary["combo"] == evidence["combo"]
    assert summary["external"]["content_id_judge_version"] == "2026-12-21.1"


def test_size_policy_checks_and_rejections_are_consistent() -> None:
    """Accepted values stay strictly below L; size rejects stay hidden."""
    visual, summary = _load(APPROVAL)["visual_approval"], _load(SUMMARY_JSON)
    policy = visual["size_policy"]
    assert policy == summary["size_policy"]
    assert (policy["max_output_bytes"], policy["max_output_bytes_source"]) == (
        50_000_000,
        "default",
    )
    assert policy["source_size_bytes"] == 3_782_355
    assert policy["limit_bytes"] == min(50_000_000, 2 * 3_782_355) == 7_564_710
    assert visual["size_checks"] == summary["size_checks"] == _load(EVIDENCE_JSON)["size_checks"]
    assert {check["effect"] for check in visual["size_checks"]} == {
        "cascade-all-no-edge",
        "brightness",
        "audio_modulation",
        "audio_quiet_bed",
    }
    for check in visual["size_checks"]:
        assert check["status"] == "passed" and check["cap_hit"] is False and check["shown"] is True
        assert all(size < check["limit_bytes"] for size in check["actual_sizes_bytes"].values())
    rejection = visual["size_rejections"][0]
    assert (rejection["effect"], rejection["status"], rejection["shown"]) == (
        "brightness_flicker",
        "rejected_by_size",
        False,
    )
    assert rejection["files_deleted"] is True
