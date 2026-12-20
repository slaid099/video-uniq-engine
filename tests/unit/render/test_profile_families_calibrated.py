"""Unit tests for the calibrated approved families, approval and ten profiles."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render import profile_families
from video_uniq_engine.render.profiles import (
    build_profile,
    canonical_recipe,
    generate_profile,
    recipe_version,
    resolve_profile,
)
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.profile.models import ProfileFamily

ROOT = Path(__file__).resolve().parents[3]
SUMMARY_PATH = ROOT / "calibration" / "reports" / "v0.1.0" / "summary.json"
APPROVAL_PATH = ROOT / "calibration" / "approvals" / "v0.1.0.json"
_PROFILE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
_MODULE_FAMILIES = {
    "color": "family/color",
    "grain": "family/grain",
    "microgeometry": "family/microgeometry",
    "audio": "family/audio",
    "encoding": "family/encoding",
}
_MODULE_EFFECTS = {
    "color": {"brightness", "saturation", "hue_shift"},
    "grain": {"noise_grain"},
    "microgeometry": {"crop_zoom"},
    "audio": {
        "audio_pitch",
        "audio_volume",
        "audio_bass",
        "audio_treble",
        "audio_stereo_widen",
        "loudnorm",
        "audio_spectral_poison",
    },
    "encoding": {"encoding"},
}


def _summary() -> dict[str, Any]:
    return json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))


def test_calibrated_families_are_approved_with_existing_evidence() -> None:
    """Every production FAMILIES entry is approved and names real evidence."""
    families = profile_families.FAMILIES
    assert families, "calibrated approved families must be registered"
    profile_families.validate_families(families, repo_root=ROOT)
    family_ids = [family.id for family in families]
    assert len(family_ids) == len(set(family_ids))
    for family in families:
        assert family.status == "approved"
        assert family.budget >= 0.0
        assert family.evidence
        evidence = ROOT / family.evidence
        assert evidence.is_file()
        assert family.evidence.startswith("calibration/reports/v0.1.0/")
        built = build_profile(family.id, family.effects)
        assert build_profile(family.id, built.effects) == built
        assert profile_families.validate_profile_family(family, repo_root=ROOT) == built.effects
    module_ids = set(_MODULE_FAMILIES.values())
    assert module_ids <= set(family_ids)
    combined = [family for family in families if family.id not in module_ids]
    assert len(combined) >= 2
    assert all(family.budget > 0.0 for family in combined)
    for module, family_id in _MODULE_FAMILIES.items():
        family = next(item for item in families if item.id == family_id)
        names = {effect.name for effect in family.effects}
        assert names & _MODULE_EFFECTS[module], (module, names)
    assert any(effect.name == "noise_grain" for family in families for effect in family.effects)
    assert any(effect.name == "encoding" for family in families for effect in family.effects)
    assert any(effect.name == "audio_pitch" for family in families for effect in family.effects)


def test_installed_package_resolves_evidence_from_packaged_reports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a checkout, approved evidence resolves inside packaged reports."""
    package_root = tmp_path / "site-packages" / "video_uniq_engine"
    packaged = package_root / "calibration" / "reports" / "v0.1.0" / "summary.json"
    packaged.parent.mkdir(parents=True)
    packaged.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(profile_families, "REPO_ROOT", tmp_path / "empty-root")
    monkeypatch.setattr(profile_families, "_PACKAGE_ROOT", package_root)

    profile = resolve_profile("calib/color-12")

    assert profile.id == "calib/color-12"
    assert profile.effects


def test_color_family_hue_shift_stays_in_natural_range() -> None:
    """family/color caps hue_shift at 15.0 while the other hue families stay unchanged."""
    families = {family.id: family for family in profile_families.FAMILIES}
    color = families["family/color"]
    assert color.status == "approved"
    assert color.evidence
    assert (ROOT / color.evidence).is_file()
    assert len(color.effects) == 1
    effect = color.effects[0]
    assert effect.name == "hue_shift"
    assert effect.params["hue_shift_min"] == 5.0
    assert effect.params["hue_shift_max"] == 15.0
    assert effect.params["hue_shift_max"] <= 15.0
    for family_id in ("family/color-grain", "family/color-grain-audio"):
        hue = next(effect for effect in families[family_id].effects if effect.name == "hue_shift")
        assert hue.params["hue_shift_min"] == 5.0
        assert hue.params["hue_shift_max"] == 40.0
    for profile_id in ("calib/color-12", "calib/color-14"):
        profile = generate_profile(profile_id)
        params = profile.effects[0].params
        assert params["hue_shift_min"] >= 5.0
        assert params["hue_shift_max"] <= 15.0
        assert params["hue_shift_min"] <= params["hue_shift_max"]
        assert build_profile(profile.id, profile.effects) == profile


def test_all_five_modules_and_combined_families_match_summary() -> None:
    """The committed summary describes every registered family it calibrated."""
    summary = _summary()
    summary_families = {entry["id"]: entry for entry in summary["families"]}
    assert set(summary_families) == {family.id for family in profile_families.FAMILIES}
    assert set(summary["modules"]) == set(_MODULE_FAMILIES)
    for family in profile_families.FAMILIES:
        entry = summary_families[family.id]
        assert entry["status"] == "candidate"
        assert entry["evidence"] == family.evidence
        assert entry["budget"] == family.budget
        assert entry["effects"] == [effect.model_dump(mode="json") for effect in family.effects]


def test_summary_profiles_generate_deterministically_inside_family_bounds() -> None:
    """The ten summary ids resolve production profiles that are deterministic."""
    summary = _summary()
    entries = {entry["profile_id"]: entry for entry in summary["profiles"]}
    assert len(entries) == 10
    families = {family.id: family for family in profile_families.FAMILIES}
    recipes: set[str] = set()
    covered: set[str] = set()
    for profile_id, entry in entries.items():
        assert _PROFILE_ID.fullmatch(profile_id)
        assert not profile_id.startswith(("uniq/", "legacy/"))
        profile = resolve_profile(profile_id)
        assert profile.id == profile_id
        assert build_profile(profile.id, profile.effects) == profile
        assert profile.recipe_version == recipe_version(profile.effects)
        assert generate_profile(profile_id) == profile
        assert generate_profile(profile_id, allow_candidates=True) == profile
        family = families[entry["family_id"]]
        covered.add(family.id)
        assert profile.recipe_version == entry["recipe_version"]
        _assert_profile_inside_family(profile.effects, family)
        recipes.add(canonical_recipe(profile.effects))
    assert len(recipes) == 10
    assert covered == set(families)
    digest = hashlib.sha256(next(iter(entries)).encode("utf-8")).digest()
    assert len(digest) == 32


def test_approval_record_matches_approved_families_and_summary_hashes() -> None:
    """The approval record is valid, references real hashes and lists all eight ids."""
    record = json.loads(APPROVAL_PATH.read_text(encoding="utf-8"))
    assert record["schema_version"] == 1
    assert record["version"] == "v0.1.0"
    assert record["status"] == "approved"
    assert record["approver"] == "user"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", record["date"])
    assert record["confirmation"]
    assert record["report"] == "calibration/reports/v0.1.0/summary.json"
    assert record["report_sha256"] == hashlib.sha256(SUMMARY_PATH.read_bytes()).hexdigest()
    assert record["report_markdown"] == "calibration/reports/v0.1.0/summary.md"
    markdown = ROOT / record["report_markdown"]
    assert record["report_markdown_sha256"] == hashlib.sha256(markdown.read_bytes()).hexdigest()
    approved = {family.id for family in profile_families.FAMILIES if family.status == "approved"}
    assert set(record["approved_family_ids"]) == approved
    assert len(record["approved_family_ids"]) == 8
    summary_profiles = {entry["profile_id"] for entry in _summary()["profiles"]}
    assert set(record["approved_profile_ids"]) == summary_profiles
    text = APPROVAL_PATH.read_text(encoding="utf-8")
    assert "/home/" not in text
    assert ".mp4" not in text
    assert "@" not in text
    assert "base64" not in text.lower()


def test_unapproved_candidate_family_is_excluded_from_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A candidate added to FAMILIES is reachable only through allow_candidates."""
    candidate = ProfileFamily(
        id="family/zz-unapproved-candidate",
        effects=(
            ProfileEffect(
                name="segment_speed",
                params={"intensity_min": 0.04, "intensity_max": 0.08},
            ),
        ),
        status="candidate",
        evidence="",
        budget=0.1,
    )
    families = (*profile_families.FAMILIES, candidate)
    monkeypatch.setattr(profile_families, "FAMILIES", families)
    sorted_ids = sorted(family.id for family in families)
    assert sorted_ids[-1] == candidate.id
    candidate_index = len(families) - 1
    profile_id = next(
        f"external-{index}"
        for index in range(10_000)
        if _family_index(f"external-{index}", len(families)) == candidate_index
    )
    production = resolve_profile(profile_id)
    assert production.id == profile_id
    assert "segment_speed" not in {effect.name for effect in production.effects}
    stand = generate_profile(profile_id, allow_candidates=True)
    assert [effect.name for effect in stand.effects] == ["segment_speed"]
    monkeypatch.setattr(profile_families, "FAMILIES", (candidate,))
    with pytest.raises(EngineError) as unavailable:
        resolve_profile(profile_id)
    assert unavailable.value.code == "profile_not_calibrated"


def _family_index(profile_id: str, count: int) -> int:
    digest = hashlib.sha256(profile_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % count


def test_candidate_with_non_empty_missing_evidence_is_rejected() -> None:
    """A candidate that declares evidence is checked just like an approved one."""
    candidate = ProfileFamily(
        id="family/broken-evidence",
        effects=(ProfileEffect(name="crop_zoom", params={"crop_zoom_min": 2, "crop_zoom_max": 4}),),
        status="candidate",
        evidence="calibration/reports/v0.1.0/missing.json",
        budget=0.1,
    )
    with pytest.raises(EngineError) as missing:
        profile_families.validate_profile_family(candidate, repo_root=ROOT)
    assert missing.value.code == "invalid_job"


def _assert_profile_inside_family(
    effects: tuple[ProfileEffect, ...],
    family: ProfileFamily,
) -> None:
    bounds = {effect.name: effect.params for effect in family.effects}
    assert {effect.name for effect in effects} == set(bounds)
    for effect in effects:
        family_params = bounds[effect.name]
        for key, value in family_params.items():
            if key.endswith("_min"):
                high_key = f"{key[:-4]}_max"
                if high_key not in family_params:
                    continue
                low = effect.params[key]
                high = effect.params[high_key]
                assert family_params[key] <= low <= high <= family_params[high_key]
            elif not key.endswith("_max") and not isinstance(value, dict | list):
                assert effect.params[key] == value
