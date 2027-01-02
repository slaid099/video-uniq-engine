"""Unit tests for admitted v0.5.0 families, slots, summary and approvals."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest
from tests.unit.effects.test_overlay_manifest import _setup

from video_uniq_engine.calibration.baseline_common import (
    DEFAULT_APPROVALS_PATH,
    load_approvals,
    resolve_profiles,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render import profile_families
from video_uniq_engine.render.channel_profiles import CHANNEL_SLOTS, SLOT_OPTIONS
from video_uniq_engine.render.profiles import (
    build_profile,
    canonical_recipe,
    generate_profile,
    prepare_overlay_manifest,
    recipe_version,
    resolve_profile,
)
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.profile.models import ProfileFamily

ROOT = Path(__file__).resolve().parents[3]
SUMMARY_PATH = ROOT / "calibration" / "reports" / "v0.5.0" / "summary.json"
V02_SUMMARY_PATH = ROOT / "calibration" / "reports" / "v0.2.0" / "summary.json"
V02_APPROVAL_PATH = ROOT / "calibration" / "approvals" / "v0.2.0.json"
V01_SUMMARY_PATH = ROOT / "calibration" / "reports" / "v0.1.0" / "summary.json"
V01_APPROVAL_PATH = ROOT / "calibration" / "approvals" / "v0.1.0.json"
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
_COMBINED_FAMILY_IDS = {
    "family/color-grain",
    "family/microgeometry-encoding",
    "family/color-grain-audio",
}
_V020_FAMILY_IDS = {
    "family/color-grade",
    "family/audio-rate",
    "family/audio-midrange-echo",
    "family/overlay-max",
    "family/segment-speed",
    "family/speed",
    "family/frame-repeat",
}
_V030_FAMILY_IDS = {
    "family/rotate",
    "family/rotation-wobble",
    "family/pip-composite",
}
_V050_FAMILY_IDS = {
    "family/cascade-all-no-edge",
    "family/audio-modulation",
    "family/audio-quiet-bed",
}
_V060_FAMILY_IDS = {
    "family/audio-chorus",
    "family/audio-flanger",
    "family/audio-compression",
    "family/audio-modulation-quiet-bed",
}
_V070_FAMILY_IDS = {
    "family/audio-eq-tilt",
    "family/audio-stereo-expand",
    "family/audio-room-reverb",
    "family/audio-chorus-flanger-compression-modulation-quiet-bed",
}
_FORBIDDEN_SIMILARITY = (
    "ss" + "im",
    "ps" + "nr",
    "vm" + "af",
    "face_" + "preservation",
    "face_" + "crop",
)
_FORBIDDEN_MARKERS = ("/home/", ".mp4", "@", "base64")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _summary() -> dict[str, Any]:
    return _load(SUMMARY_PATH)


def _family_evidence_matches(family: Any) -> bool:
    if family.id in _V030_FAMILY_IDS:
        expected = "calibration/reports/v0.3.0/evidence.json"
    elif family.id in _V050_FAMILY_IDS:
        expected = "calibration/reports/v0.5.0/evidence.json"
    elif family.id in _V060_FAMILY_IDS:
        expected = "calibration/reports/v0.6.0/evidence.json"
    elif family.id in _V070_FAMILY_IDS:
        expected = "calibration/reports/v0.7.0/evidence.json"
    elif family.id in _V020_FAMILY_IDS:
        expected = "calibration/reports/v0.2.0/evidence.json"
    else:
        return family.evidence == "calibration/reports/v0.1.0/summary.json"
    return family.evidence == expected and bool(family.description) and family.budget == 0.0


def test_calibrated_families_are_approved_with_existing_evidence() -> None:
    """Every production family is approved and names real per-family evidence."""
    families = profile_families.FAMILIES
    assert families, "approved families must be registered"
    profile_families.validate_families(families, repo_root=ROOT)
    family_ids = [family.id for family in families]
    assert len(family_ids) == len(set(family_ids))
    for family in families:
        assert family.status == "approved"
        assert family.budget >= 0.0
        assert family.evidence
        evidence = ROOT / family.evidence
        assert evidence.is_file()
        assert family.evidence in {
            "calibration/reports/v0.1.0/summary.json",
            "calibration/reports/v0.2.0/evidence.json",
            "calibration/reports/v0.3.0/evidence.json",
            "calibration/reports/v0.5.0/evidence.json",
            "calibration/reports/v0.6.0/evidence.json",
            "calibration/reports/v0.7.0/evidence.json",
        }
        assert _family_evidence_matches(family)
        built = build_profile(family.id, family.effects)
        assert build_profile(family.id, built.effects) == built
        assert profile_families.validate_profile_family(family, repo_root=ROOT) == built.effects
    module_ids = set(_MODULE_FAMILIES.values())
    assert module_ids <= set(family_ids)
    combined = [family for family in families if family.id not in module_ids]
    assert len(combined) >= 2
    assert all(
        family.budget > 0.0
        for family in combined
        if family.evidence.endswith("v0.1.0/summary.json")
    )
    for module, family_id in _MODULE_FAMILIES.items():
        family = next(item for item in families if item.id == family_id)
        names = {effect.name for effect in family.effects}
        assert names & _MODULE_EFFECTS[module], (module, names)
    assert any(effect.name == "noise_grain" for family in families for effect in family.effects)
    assert any(effect.name == "encoding" for family in families for effect in family.effects)
    assert any(effect.name == "audio_pitch" for family in families for effect in family.effects)


def test_new_families_match_confirmed_evidence_and_skip_overlay_min() -> None:
    """Confirmed solo candidates enter FAMILIES with their ladder ranges."""
    families = {family.id: family for family in profile_families.FAMILIES}
    assert set(families) >= _V020_FAMILY_IDS
    assert "family/overlay-min" not in families
    assert [effect.name for effect in families["family/color-grade"].effects] == [
        "contrast",
        "gamma",
    ]
    assert [effect.name for effect in families["family/audio-midrange-echo"].effects] == [
        "audio_midrange",
        "audio_echo",
    ]
    overlay = families["family/overlay-max"].effects[0]
    assert overlay.name == "overlay"
    assert overlay.params["overlay_probability_min"] > 0.0
    assert (
        overlay.params["overlay_probability_min"]
        <= overlay.params["overlay_probability_max"]
        <= 1.0
    )
    frame_repeat = families["family/frame-repeat"].effects[0].params
    assert frame_repeat["frame_repeat_probability_min"] == 0.10
    assert frame_repeat["frame_repeat_probability_max"] == 0.25
    assert families["family/segment-speed"].effects[0].params["factor_min"] == 0.90
    assert families["family/segment-speed"].effects[0].params["factor_max"] == 1.10
    assert families["family/speed"].effects[0].params["speed_min"] == 0.95
    assert families["family/speed"].effects[0].params["speed_max"] == 1.05
    assert families["family/audio-rate"].effects[0].params["audio_rate_min"] == 0.97
    assert families["family/audio-rate"].effects[0].params["audio_rate_max"] == 1.03
    assert not _COMBINED_FAMILY_IDS & _V020_FAMILY_IDS
    rotate = families["family/rotate"].effects[0]
    assert rotate.name == "rotate"
    assert rotate.params["rotate_min"] == -180.0
    assert rotate.params["rotate_max"] == 4.0
    wobble = families["family/rotation-wobble"].effects[0]
    assert wobble.params["rotation_wobble_depth_min"] == 0.0
    assert wobble.params["rotation_wobble_depth_max"] == 2.0
    pip = families["family/pip-composite"].effects[0]
    assert pip.name == "pip_composite"
    assert pip.params["pip_composite_mode"] == "self_blur"
    assert pip.params["pip_require_asset"] is False
    assert pip.params["pip_self_blur_scale_min"] == pip.params["pip_self_blur_scale_max"] == 0.85


def test_installed_package_resolves_evidence_from_packaged_reports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a checkout, approved evidence resolves inside packaged reports."""
    package_root = tmp_path / "site-packages" / "video_uniq_engine"
    for version, name in (
        ("v0.1.0", "summary.json"),
        ("v0.2.0", "evidence.json"),
        ("v0.2.0", "summary.json"),
        ("v0.3.0", "evidence.json"),
        ("v0.3.0", "summary.json"),
        ("v0.5.0", "evidence.json"),
        ("v0.5.0", "summary.json"),
        ("v0.6.0", "evidence.json"),
        ("v0.6.0", "summary.json"),
        ("v0.7.0", "evidence.json"),
        ("v0.7.0", "summary.json"),
    ):
        packaged = package_root / "calibration" / "reports" / version / name
        packaged.parent.mkdir(parents=True, exist_ok=True)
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
    color_profiles = [
        entry for entry in _summary()["profiles"] if entry["family_id"] == "family/color"
    ]
    assert color_profiles
    for entry in color_profiles:
        profile = generate_profile(entry["profile_id"])
        params = profile.effects[0].params
        assert params["hue_shift_min"] >= 5.0
        assert params["hue_shift_max"] <= 15.0
        assert params["hue_shift_min"] <= params["hue_shift_max"]
        assert build_profile(profile.id, profile.effects, with_resolution_class=True) == profile


def test_summary_describes_current_families_and_fixed_slots() -> None:
    """The committed v0.3 summary matches every approved family and slot table."""
    summary = _summary()
    assert summary["version"] == "v0.5.0"
    assert summary["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert summary["evidence"] == "calibration/reports/v0.5.0/evidence.json"
    assert summary["slots"] == {
        slot: list(SLOT_OPTIONS[slot][: len(options)]) for slot, options in summary["slots"].items()
    }
    approved = {family.id for family in profile_families.FAMILIES if family.status == "approved"}
    slots = {option for options in summary["slots"].values() for option in options}
    assert slots <= approved
    assert not slots & _COMBINED_FAMILY_IDS
    assert summary["slots"]["overlay"]
    summary_families = {entry["id"]: entry for entry in summary["families"]}
    families = {family.id: family for family in profile_families.FAMILIES}
    assert len(summary_families) == 21
    assert set(summary_families) <= set(families)
    for family_id, entry in summary_families.items():
        family = families[family_id]
        assert entry["status"] == "approved"
        assert entry["evidence"] == family.evidence
        assert entry["budget"] == family.budget
        assert entry["description"] == family.description
        assert entry["effects"] == [effect.model_dump(mode="json") for effect in family.effects]


def test_summary_profiles_generate_deterministically_inside_family_bounds() -> None:
    """The summary ids cover every family and include two overlay profiles."""
    summary = _summary()
    entries = {entry["profile_id"]: entry for entry in summary["profiles"]}
    assert len(entries) >= len(summary["families"]) == 21
    families = {family.id: family for family in profile_families.FAMILIES}
    recipes: set[str] = set()
    covered: set[str] = set()
    overlay_profiles: list[dict[str, Any]] = []
    for profile_id, entry in entries.items():
        assert _PROFILE_ID.fullmatch(profile_id)
        assert not profile_id.startswith(("uniq/", "legacy/"))
        if entry["kind"] == "combined":
            effects = tuple(
                ProfileEffect(name=effect["name"], params=effect["params"])
                for effect in entry["effects"]
            )
            built = build_profile(profile_id, effects)
            assert built.id == profile_id
            assert built.recipe_version == entry["recipe_version"]
            assert entry["effects"] == [effect.model_dump(mode="json") for effect in built.effects]
            assert set(entry["family_ids"]) <= set(families)
            recipes.add(canonical_recipe(built.effects))
            continue
        profile = resolve_profile(profile_id)
        assert profile.id == profile_id
        assert build_profile(profile.id, profile.effects, with_resolution_class=True) == profile
        assert profile.recipe_version == recipe_version(profile.effects, profile.id)
        assert generate_profile(profile_id) == profile
        assert generate_profile(profile_id, allow_candidates=True) == profile
        family = families[entry["family_id"]]
        covered.add(family.id)
        assert profile.recipe_version == recipe_version(profile.effects, profile.id)
        assert entry["recipe_version"] == recipe_version(profile.effects)
        assert entry["effects"] == [effect.model_dump(mode="json") for effect in profile.effects]
        _assert_profile_inside_family(profile.effects, family)
        recipes.add(canonical_recipe(profile.effects))
        overlay = next(
            (effect for effect in profile.effects if effect.name == "overlay"),
            None,
        )
        if overlay is not None and overlay.params["overlay_probability_min"] > 0.0:
            overlay_profiles.append(entry)
    assert len(recipes) == len(entries)
    assert covered == {entry["id"] for entry in summary["families"]}
    assert len(overlay_profiles) >= 2
    for entry in overlay_profiles:
        family = families[entry["family_id"]]
        params = family.effects[0].params
        assert params["overlay_probability_min"] > 0.0


def test_summary_records_probe_and_rejected_effects() -> None:
    """The summary pins the judge, the honest probe totals and rejections."""
    summary = _summary()
    assert summary["external"]["content_id_judge_version"] == "2026-12-21.1"
    assert summary["probe"]["judge_version"] == "2026-12-21.1"
    assert summary["probe"]["totals"]["comparisons"] == 240
    rejected = {entry["effect"]: entry for entry in summary["rejected_effects"]}
    assert {
        "edge_detect",
        "audio_time_warp",
        "audio_replace",
        "audio_noise",
        "aspect_ratio_fill",
        "pad",
        "brightness_flicker",
    } <= set(rejected)
    assert rejected["brightness_flicker"]["status"] == "rejected_by_size"
    assert summary["visual_approval"]["date"] == "2026-12-30"
    assert "control" not in summary


def test_v010_approval_record_stays_frozen_and_consistent() -> None:
    """The historical v0.1.0 approval still matches its frozen summary snapshot."""
    record = _load(V01_APPROVAL_PATH)
    summary = _load(V01_SUMMARY_PATH)
    assert record["version"] == "v0.1.0"
    assert record["report"] == "calibration/reports/v0.1.0/summary.json"
    assert record["report_sha256"] == hashlib.sha256(V01_SUMMARY_PATH.read_bytes()).hexdigest()
    assert record["report_markdown"] == "calibration/reports/v0.1.0/summary.md"
    markdown = ROOT / record["report_markdown"]
    assert record["report_markdown_sha256"] == hashlib.sha256(markdown.read_bytes()).hexdigest()
    frozen_families = {entry["id"] for entry in summary["families"]}
    assert set(record["approved_family_ids"]) == frozen_families
    assert len(record["approved_family_ids"]) == 8
    frozen_profiles = {entry["profile_id"] for entry in summary["profiles"]}
    assert set(record["approved_profile_ids"]) == frozen_profiles


def test_v020_approval_record_stays_frozen_and_consistent() -> None:
    """The historical v0.2 approval still matches its frozen summary snapshot."""
    record = _load(V02_APPROVAL_PATH)
    summary = _load(V02_SUMMARY_PATH)
    assert record["schema_version"] == 1
    assert record["version"] == "v0.2.0"
    assert record["status"] == "approved"
    assert record["approver"] == "user"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", record["date"])
    assert record["confirmation"]
    assert record["report"] == "calibration/reports/v0.2.0/summary.json"
    assert record["report_sha256"] == hashlib.sha256(V02_SUMMARY_PATH.read_bytes()).hexdigest()
    assert record["report_markdown"] == "calibration/reports/v0.2.0/summary.md"
    markdown = ROOT / record["report_markdown"]
    assert record["report_markdown_sha256"] == hashlib.sha256(markdown.read_bytes()).hexdigest()
    frozen_families = {entry["id"] for entry in summary["families"]}
    assert set(record["approved_family_ids"]) == frozen_families
    assert record["approved_family_ids"] == sorted(record["approved_family_ids"])
    frozen_profiles = {entry["profile_id"] for entry in summary["profiles"]}
    assert set(record["approved_profile_ids"]) == frozen_profiles
    _assert_visual_approval(record["visual_approval"], summary)
    for path in (V02_APPROVAL_PATH, V02_SUMMARY_PATH, ROOT / record["report_markdown"]):
        _assert_forbidden_tokens(path)
    for ladder in record["visual_approval"]["ladders"]:
        for value in ladder["values"]:
            assert not set(value) & {"metrics", "ssim", "psnr"}


def test_default_approvals_load_v060_and_resolve_its_profiles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The default approval path points at v0.7.0 and resolves its profile list."""
    assert Path("calibration/approvals/v0.7.0.json") == DEFAULT_APPROVALS_PATH
    monkeypatch.chdir(ROOT)
    record = _load(ROOT / DEFAULT_APPROVALS_PATH)
    loaded = load_approvals(DEFAULT_APPROVALS_PATH)
    assert loaded == record["approved_profile_ids"]
    assert resolve_profiles(None, DEFAULT_APPROVALS_PATH) == loaded
    assert resolve_profiles([loaded[0]], DEFAULT_APPROVALS_PATH) == [loaded[0]]
    with pytest.raises(EngineError):
        resolve_profiles(["calib/not-approved"], DEFAULT_APPROVALS_PATH)
    for approval in (
        V01_APPROVAL_PATH,
        V02_APPROVAL_PATH,
        ROOT / "calibration" / "approvals" / "v0.3.0.json",
        ROOT / "calibration" / "approvals" / "v0.5.0.json",
    ):
        assert load_approvals(approval) == _load(approval)["approved_profile_ids"]


def test_overlay_profiles_prepare_a_temporary_manifest_without_invalid_job(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Overlay production and calib profiles accept a valid temporary asset."""
    _, manifest = _setup(
        tmp_path,
        monkeypatch,
        [("cal-a", "overlays/cal-a.mp4", b"overlay-bytes")],
    )
    overlay_profiles = [
        resolve_profile("uniq/overlay-v1"),
        *[
            resolve_profile(entry["profile_id"])
            for entry in _summary()["profiles"]
            if any(effect["name"] == "overlay" for effect in entry["effects"])
        ],
    ]
    assert len(overlay_profiles) >= 3
    for profile in overlay_profiles:
        pool = prepare_overlay_manifest(profile, manifest)
        assert pool is not None
        assert [asset.asset_id for asset in pool.assets] == ["cal-a"]
    plain = build_profile(
        "calib/no-overlay",
        (ProfileEffect(name="hue_shift", params={}),),
    )
    with pytest.raises(EngineError) as invalid:
        prepare_overlay_manifest(plain, manifest)
    assert invalid.value.code == "invalid_job"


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


def _assert_visual_approval(visual: dict[str, Any], summary: dict[str, Any]) -> None:
    """The historical visual gate covers every v0.2 family and matches its bounds."""
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", visual["date"])
    messages = visual["messages"]
    assert messages
    confirmation = (
        "Смотри, всё полностью принимаю по сильнейшему значению. Тебя такой ответ устроит?"
    )
    assert confirmation in messages
    assert "Запускай." in messages
    assert "Качественно, всё хорошо." in messages
    families = {entry["id"]: entry for entry in summary["families"]}
    v01_families = {entry["id"] for entry in _load(V01_SUMMARY_PATH)["families"]}
    new_families = set(families) - v01_families
    ladders = {ladder["family_id"]: ladder for ladder in visual["ladders"]}
    assert set(ladders) == new_families
    for family_id, ladder in ladders.items():
        assert 4 <= len(ladder["values"]) <= 6, family_id
        assert ladder["slot"] in CHANNEL_SLOTS
        assert ladder["values"][0]["case_id"].startswith("ladder-")
        for value in ladder["values"]:
            assert value["effects"]
        assert ladder["verdict"]
        _assert_accepted_inside_family(families[family_id], ladder["accepted"])
    overlay = ladders["family/overlay-max"]
    assert overlay["accepted"]["overlay_probability_min"] == 1.0
    assert overlay["accepted"]["overlay_probability_max"] == 1.0
    assert 0.5 not in overlay["accepted"].values()
    control = visual["control"]
    assert control["case_id"] == summary["control"]["case_id"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", control["date"])
    assert control["verdict"] == "accepted"
    assert control["message"]


def _assert_accepted_inside_family(family: dict[str, Any], accepted: dict[str, Any]) -> None:
    bounds = {effect["name"]: effect["params"] for effect in family["effects"]}
    merged = {key: value for params in bounds.values() for key, value in params.items()}
    for key, value in accepted.items():
        assert key in merged, (family["id"], key)
        if isinstance(value, bool):
            assert value == merged[key]
            continue
        if key.endswith("_min"):
            high_key = f"{key[:-4]}_max"
            assert high_key in accepted
            assert merged[key] <= value <= accepted[high_key] <= merged[high_key]
        elif not key.endswith("_max"):
            assert value == merged[key]


def _assert_forbidden_tokens(path: Path) -> None:
    text = path.read_text(encoding="utf-8").lower()
    for token in _FORBIDDEN_SIMILARITY + _FORBIDDEN_MARKERS:
        assert token not in text, (path.name, token)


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
