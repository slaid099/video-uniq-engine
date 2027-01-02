"""Committed v0.8.0 profiles, resolution classes, geometry and metadata policy."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.render.channel_profiles import CHANNEL_SLOTS, SLOT_OPTIONS
from video_uniq_engine.render.profile_families import (
    V080_PROFILE_BLUEPRINTS,
    generate_profile,
)
from video_uniq_engine.render.profile_family_data import FAMILIES
from video_uniq_engine.render.profiles import profile_normalizes_geometry
from video_uniq_engine.render.recipe import canonical_recipe, recipe_version
from video_uniq_engine.render.resolution_class import (
    RESOLUTION_CLASS_VERSION,
    FULL_HD_1080x1920,
    HD_720x1280,
    map_profile_resolution_class,
)
from video_uniq_engine.schemas.profile.models import ProfileFamily
from video_uniq_engine.schemas.qc.models import Geometry

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "calibration" / "reports" / "v0.8.0"
SUMMARY = REPORTS / "summary.json"
SUMMARY_MD = REPORTS / "summary.md"
EVIDENCE = REPORTS / "evidence.json"
EVIDENCE_MD = REPORTS / "evidence.md"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.8.0.json"
FULL_HD = "full_hd_1080x1920"
HD = "hd_720x1280"
JUDGE_KEYS = (
    '"score"',
    '"similarity"',
    "face_preservation",
    "face_crop",
    "ssim",
    "psnr",
    "vmaf",
)
TARGETS = {
    FULL_HD: Geometry(width=1080, height=1920),
    HD: Geometry(width=720, height=1280),
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _profiles() -> dict[str, dict[str, Any]]:
    return {entry["profile_id"]: entry for entry in _load(SUMMARY)["profiles"]}


def test_all_40_profiles_keep_family_effects_ranges_and_class() -> None:
    """Every approved id keeps its family/effects/ranges and gains one class."""
    profiles = _profiles()
    approval = _load(APPROVAL)

    assert set(profiles) == set(V080_PROFILE_BLUEPRINTS) == set(approval["approved_profile_ids"])
    assert len(profiles) == 40
    assert len({entry["family_id"] for entry in profiles.values()}) == len(
        {family.id for family in FAMILIES if family.status == "approved"}
    )
    for profile_id, entry in profiles.items():
        profile = generate_profile(profile_id)
        assert entry["resolution_class"] == profile.resolution_class
        assert entry["resolution_class_version"] == profile.resolution_class_version
        assert entry["recipe_version"] == profile.recipe_version
        assert entry["target_geometry"] == TARGETS[entry["resolution_class"]].model_dump()
        assert entry["effects"] == [
            {"name": effect.name, "params": effect.params} for effect in profile.effects
        ]
        assert entry["ranges"]
        assert entry["status"] == "passed"
        assert profile_normalizes_geometry(profile) is True
        assert profile.target_geometry == TARGETS[entry["resolution_class"]]


def test_both_classes_are_present_and_full_hd_is_the_majority() -> None:
    """The mapping yields two classes with the agreed Full HD skew."""
    entries = list(_profiles().values())
    classes = [entry["resolution_class"] for entry in entries]

    assert set(classes) == {FULL_HD, HD}
    assert classes.count(FULL_HD) == 31
    assert classes.count(HD) == 9
    assert classes.count(FULL_HD) > classes.count(HD)
    assert {
        (entry["target_geometry"]["width"], entry["target_geometry"]["height"]) for entry in entries
    } == {(1080, 1920), (720, 1280)}
    policy = _load(APPROVAL)["resolution_class"]
    assert policy["skew"] == "full_hd_majority"
    assert policy["no_other_classes"] is True


def test_class_goldens_match_the_deterministic_mapping() -> None:
    """The 40 profile and 5 channel goldens equal the live mapping function."""
    from tests.fixtures.resolution_classes import (
        CHANNEL_RESOLUTION_CLASS_GOLDENS,
        PROFILE_RESOLUTION_CLASS_GOLDENS,
    )

    for profile_id, expected in PROFILE_RESOLUTION_CLASS_GOLDENS.items():
        assert map_profile_resolution_class(profile_id).id == expected
    for channel_id, expected in CHANNEL_RESOLUTION_CLASS_GOLDENS.items():
        assert map_profile_resolution_class(f"channel/{channel_id}").id == expected
    assert map_profile_resolution_class("channel/alpha") == map_profile_resolution_class(
        "channel/alpha"
    )
    assert FULL_HD_1080x1920.width == 1080
    assert FULL_HD_1080x1920.height == 1920
    assert HD_720x1280.width == 720
    assert HD_720x1280.height == 1280


def test_class_and_mapping_version_are_part_of_the_recipe_and_seed_material() -> None:
    """The canonical recipe pins the class; a class change changes the version."""
    entry = _profiles()["calib/color-1"]
    profile = generate_profile("calib/color-1")
    canonical = canonical_recipe(profile.effects, profile.id)

    assert f'"resolution_class":"{FULL_HD}"' in canonical
    assert f'"resolution_class_version":"{RESOLUTION_CLASS_VERSION}"' in canonical
    assert profile.recipe_version == recipe_version(profile.effects, profile.id)
    assert profile.recipe_version != recipe_version(profile.effects)
    assert entry["recipe_version"] == recipe_version(profile.effects, profile.id)


def test_v080_blueprints_cover_every_approved_id_without_hash_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No approved profile falls back to the family hash generator."""
    from video_uniq_engine.render import profile_families

    def fail(*_: object) -> int:
        raise AssertionError("hash family fallback used for an approved id")

    monkeypatch.setattr(profile_families, "_profile_hash", fail)
    for profile_id in V080_PROFILE_BLUEPRINTS:
        profile = generate_profile(profile_id)
        assert profile.id == profile_id
        assert profile.resolution_class in {FULL_HD, HD}
        assert profile.target_geometry == TARGETS[profile.resolution_class]


def test_class_is_not_a_family_or_effect_attribute() -> None:
    """ProfileFamily has no class field and no v0.8 family module exists."""
    assert "resolution_class" not in ProfileFamily.model_fields
    assert all(not hasattr(family, "resolution_class") for family in FAMILIES)
    assert len([family for family in FAMILIES if family.status == "approved"]) == 29
    assert not (ROOT / "src/video_uniq_engine/render/profile_family_v080.py").exists()


def test_metadata_policy_and_geometry_facts_are_consistent() -> None:
    """Summary and evidence share the class frames and clean metadata policy."""
    summary = _load(SUMMARY)
    evidence = _load(EVIDENCE)
    policy = summary["metadata_policy"]

    assert summary["frame_formats"] == [
        {"resolution_class": FULL_HD, "width": 1080, "height": 1920, "aspect": "9:16"},
        {"resolution_class": HD, "width": 720, "height": 1280, "aspect": "9:16"},
    ]
    assert evidence["frame_formats"] == summary["frame_formats"]
    assert policy["fps_policy"] == "source_unchanged"
    assert policy["device_policy"] == "out_of_scope"
    assert policy["classes_policy"] == "only_two_classes"
    assert policy["rotation_preserved"] is True
    assert policy["strip_chapters"] is True
    assert policy["strip_source_tags"] is True
    assert evidence["metadata"] == policy
    assert evidence["geometry"]["fit"] == "scale-to-cover plus centered crop"
    assert evidence["geometry"]["pad"] is False
    assert evidence["geometry"]["letterbox"] is False
    assert evidence["geometry"]["expected_geometry"] == "profile resolution class"
    assert evidence["geometry"]["fps_policy"] == "source_unchanged"
    assert evidence["format_checks"] == {FULL_HD: "passed", HD: "passed"}
    assert evidence["size"]["strict"] == "output < L"
    assert evidence["size"]["cap_hit"] is False


def test_overlay_profiles_and_non_overlay_counts_are_preserved() -> None:
    """Two overlay and 38 non-overlay profiles keep their original kind."""
    entries = list(_profiles().values())
    overlays = [
        entry
        for entry in entries
        if any(effect["name"] == "overlay" for effect in entry["effects"])
    ]
    combined = [entry for entry in entries if entry["kind"] == "combined"]

    assert len(overlays) == 2
    assert len(entries) - len(overlays) == 38
    assert len(combined) == 10
    assert _load(EVIDENCE)["non_overlay_profile_ids"] == [
        entry["profile_id"] for entry in entries if entry not in overlays
    ]


def test_summary_and_evidence_are_consistent_with_the_approval() -> None:
    """Summary, evidence, approval, FAMILIES and profiles agree on every id."""
    record = _load(APPROVAL)
    summary = _load(SUMMARY)
    evidence = _load(EVIDENCE)
    approved_families = sorted(family.id for family in FAMILIES if family.status == "approved")

    assert summary["version"] == evidence["version"] == "v0.8.0"
    assert summary["evidence"] == "calibration/reports/v0.8.0/evidence.json"
    assert evidence["approval"] == "calibration/approvals/v0.8.0.json"
    assert {entry["id"] for entry in summary["families"]} == set(approved_families)
    assert evidence["families"]["ids"] == approved_families
    assert evidence["families"]["approved_count"] == 29
    assert evidence["families"]["new_ids"] == []
    assert evidence["families"]["effects_count"] == len(EFFECT_REGISTRY) == 68
    assert evidence["slots"]["count"] == len(CHANNEL_SLOTS) == 9
    assert summary["slots"] == {slot: list(SLOT_OPTIONS[slot]) for slot in CHANNEL_SLOTS}
    assert [entry["profile_id"] for entry in summary["profiles"]] == record["approved_profile_ids"]
    evidence_profiles = {entry["profile_id"]: entry for entry in evidence["profiles"]}
    for entry in summary["profiles"]:
        evidence_entry = evidence_profiles[entry["profile_id"]]
        assert evidence_entry["recipe_version"] == entry["recipe_version"]
        assert evidence_entry["resolution_class"] == entry["resolution_class"]
        assert evidence_entry["target_geometry"] == entry["target_geometry"]
        assert entry["resolution_class"] in {FULL_HD, HD}
        goldens = record["resolution_class"]["goldens"]
        assert entry["resolution_class"] == goldens[entry["profile_id"]]
        recipes = record["resolution_class"]["profile_recipe_versions"]
        assert entry["recipe_version"] == recipes[entry["profile_id"]]
    assert len(summary["profiles"]) == 40
    assert sum(1 for entry in summary["profiles"] if entry["kind"] == "combined") == 10
    overlays = [
        entry
        for entry in summary["profiles"]
        if any(effect["name"] == "overlay" for effect in entry["effects"])
    ]
    assert len(overlays) == 2
    assert evidence["non_overlay_profile_ids"] == [
        entry["profile_id"] for entry in summary["profiles"] if entry not in overlays
    ]
    assert summary["metadata_policy"] == record["metadata_policy"]
    assert evidence["metadata"] == record["metadata_policy"]
    assert summary["resolution_class"] == record["resolution_class"]
    assert evidence["resolution_class"] == record["resolution_class"]
    assert summary["visual_approval"] == record["visual_approval"]
    assert evidence["visual_approval"] == record["visual_approval"]
    assert summary["heldout"]["status"] == "pending_release_work_order"
    assert summary["heldout"]["work_order"] == "release-v080"


def test_artifacts_have_no_media_paths_or_judge_metrics() -> None:
    """New artifacts stay relative and free of media, base64 and judge metrics."""
    paths = (APPROVAL, SUMMARY, SUMMARY_MD, EVIDENCE, EVIDENCE_MD)
    for path in paths:
        text = path.read_text(encoding="utf-8").lower()
        for token in ("/home/", "/tmp/", ".mp4", "@", "base64", "ssim", "psnr", "vmaf"):
            assert token not in text, (path.name, token)
        for key in JUDGE_KEYS:
            assert key not in text, (path.name, key)
    assert len(SUMMARY.read_bytes()) < 200_000
    assert len(SUMMARY_MD.read_bytes()) < 100_000
    assert len(EVIDENCE.read_bytes()) < 200_000
    assert len(EVIDENCE_MD.read_bytes()) < 100_000
