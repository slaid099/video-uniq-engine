"""Unit tests for profile registration and deterministic recipe versions."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.fixtures.profiles import TEST_EFFECT_NAME

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import (
    LEGACY_PROFILE_ID,
    PRODUCTION_PROFILES,
    PROFILE_REGISTRY,
    UNIQ_OVERLAY_V1_ID,
    UNIQ_SEGMENT_SPEED_V1_ID,
    V080_PROFILE_BLUEPRINTS,
    Profile,
    build_profile,
    canonical_recipe,
    generate_profile,
    profile_from_job,
    profiles_manifest,
    recipe_version,
    register_production_profiles,
    register_profile,
    resolve_profile,
)
from video_uniq_engine.render.resolution_class import (
    RESOLUTION_CLASS_VERSION,
    FULL_HD_1080x1920,
    HD_720x1280,
    map_profile_resolution_class,
)
from video_uniq_engine.render.seed import derive_seed
from video_uniq_engine.schemas.job.models import Job, ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry

UNIQ_SEGMENT_SPEED_V1_RECIPE_VERSION = (
    "ae0f474f50bab26d19440b6977cac8db75a885e3c7282c0460b1f47a0b457ab9"
)


def _segment_effect(**params: object) -> ProfileEffect:
    """Build a segment-speed profile entry with optional parameters."""
    return ProfileEffect(name="segment_speed", params=dict(params))


def test_recipe_version_is_deterministic_and_order_sensitive() -> None:
    """Canonical recipes hash the same content and different order differently."""
    first = _segment_effect()
    second = ProfileEffect(name=TEST_EFFECT_NAME, params={"axis": "horizontal"})

    assert canonical_recipe((first,)) == canonical_recipe((first,))
    assert recipe_version((first,)) == recipe_version((_segment_effect(),))
    assert recipe_version((first, second)) != recipe_version((second, first))
    assert recipe_version((first, second)) != recipe_version((first,))


def test_recipe_version_changes_with_parameters() -> None:
    """A parameter change changes the deterministic recipe version."""
    left = build_profile("p", (_segment_effect(factor_min=0.9),))
    right = build_profile("p", (_segment_effect(factor_min=0.8),))

    assert left.recipe_version != right.recipe_version


def test_build_profile_canonicalizes_typed_parameters() -> None:
    """Validated parameters are stored in their canonical dumped form."""
    profile = build_profile("p", (_segment_effect(),))

    assert profile.effects[0].params["intensity_min"] == 0.04
    assert profile.effects[0].params["distribution"] == "uniform"


def test_build_profile_rejects_empty_duplicate_and_unknown_effects() -> None:
    """A profile is a non-empty ordered set of known effect names."""
    with pytest.raises(EngineError) as empty:
        build_profile("p", ())
    with pytest.raises(EngineError) as duplicate:
        build_profile("p", (_segment_effect(), _segment_effect()))
    with pytest.raises(EngineError) as unknown:
        build_profile("p", (ProfileEffect(name="missing/effect", params={}),))

    assert empty.value.code == "invalid_job"
    assert duplicate.value.code == "invalid_job"
    assert unknown.value.code == "unknown_effect"


def test_build_profile_rejects_invalid_typed_parameters() -> None:
    """Parameters outside an effect's typed contract never enter a profile."""
    with pytest.raises(EngineError) as excinfo:
        build_profile("p", (_segment_effect(intensity_min=0.0),))

    assert excinfo.value.code == "invalid_job"


def test_register_and_resolve_profile() -> None:
    """Profiles are resolved only from the explicit registry."""
    profile = build_profile("test/registry", (_segment_effect(),))
    register_profile(profile)
    try:
        assert resolve_profile(profile.id) == profile
        with pytest.raises(EngineError) as excinfo:
            resolve_profile("uniq/missing")
        assert excinfo.value.code == "unknown_profile"
    finally:
        PROFILE_REGISTRY.pop(profile.id, None)


def test_register_profile_refuses_a_conflicting_replacement() -> None:
    """Registering another recipe under the same id is a permanent error."""
    first = build_profile("test/conflict", (_segment_effect(),))
    second = build_profile("test/conflict", (_segment_effect(factor_min=0.9),))
    register_profile(first)
    try:
        with pytest.raises(EngineError) as excinfo:
            register_profile(second)
        assert excinfo.value.code == "invalid_job"
    finally:
        PROFILE_REGISTRY.pop(first.id, None)


def test_profile_from_job_builds_the_legacy_profile() -> None:
    """A v1 job becomes the internal legacy profile without inventing products."""
    job = Job.model_validate(
        {
            "schema_version": 1,
            "input": "/tmp/input.mp4",
            "output": "/tmp/output.mp4",
            "seed": 42,
            "recipe": {"effects": [{"name": "segment_speed"}]},
        }
    )

    profile = profile_from_job(job)

    assert profile.id == LEGACY_PROFILE_ID
    assert profile.effects[0].name == "segment_speed"
    assert profile.recipe_version == recipe_version(profile.effects)
    assert profile.resolution_class == ""
    assert profile.target_geometry is None
    assert isinstance(profile, Profile)


def test_production_profile_has_a_stable_recipe_version() -> None:
    """The uniq profile is the documented segment-speed recipe and nothing else."""
    register_production_profiles()
    profile = resolve_profile(UNIQ_SEGMENT_SPEED_V1_ID)

    assert profile.recipe_version == UNIQ_SEGMENT_SPEED_V1_RECIPE_VERSION
    assert profile.recipe_version == recipe_version(profile.effects, profile.id)
    assert profile.resolution_class == map_profile_resolution_class(profile.id).id
    assert profile.resolution_class_version == RESOLUTION_CLASS_VERSION
    assert profile.target_geometry == Geometry(width=1080, height=1920)
    assert [effect.name for effect in profile.effects] == ["segment_speed"]
    assert profile.effects[0].params == {
        "distribution": "uniform",
        "factor_max": 1.04,
        "factor_min": 0.96,
        "intensity_max": 0.08,
        "intensity_min": 0.04,
    }
    assert tuple(production.id for production in PRODUCTION_PROFILES) == (
        UNIQ_SEGMENT_SPEED_V1_ID,
        UNIQ_OVERLAY_V1_ID,
    )


def test_overlay_production_profile_applies_the_confirmed_asset() -> None:
    """uniq/overlay-v1 is an explicit overlay profile without evidence requirements."""
    profile = resolve_profile(UNIQ_OVERLAY_V1_ID)

    assert profile.id == UNIQ_OVERLAY_V1_ID
    assert [effect.name for effect in profile.effects] == ["overlay"]
    params = profile.effects[0].params
    assert params["overlay_probability_min"] > 0.0
    assert params["overlay_probability_min"] <= params["overlay_probability_max"] <= 1.0
    assert params["overlay_require_asset"] is True
    assert build_profile(profile.id, profile.effects, with_resolution_class=True) == profile


def test_register_production_profiles_is_idempotent() -> None:
    """A repeated registration keeps the same profile and recipe version."""
    register_production_profiles()
    first = resolve_profile(UNIQ_SEGMENT_SPEED_V1_ID)

    register_production_profiles()

    assert resolve_profile(UNIQ_SEGMENT_SPEED_V1_ID) == first
    assert first.recipe_version == UNIQ_SEGMENT_SPEED_V1_RECIPE_VERSION


def test_conflicting_production_registration_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A different recipe under a production id never replaces the registered one."""
    conflicting = build_profile(
        UNIQ_SEGMENT_SPEED_V1_ID,
        (_segment_effect(factor_min=0.9),),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, UNIQ_SEGMENT_SPEED_V1_ID, conflicting)

    with pytest.raises(EngineError) as excinfo:
        register_production_profiles()

    assert excinfo.value.code == "invalid_job"
    assert PROFILE_REGISTRY[UNIQ_SEGMENT_SPEED_V1_ID] == conflicting


def test_profiles_manifest_lists_only_production_profiles_sorted_by_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The manifest is the id-sorted production view, never the test registry."""
    test_only = build_profile("test/manifest", (_segment_effect(),))
    second = build_profile("aaa/other", (_segment_effect(),))
    monkeypatch.setattr(
        "video_uniq_engine.render.profiles.PRODUCTION_PROFILES",
        (PRODUCTION_PROFILES[0], second),
    )
    register_profile(test_only)
    try:
        manifest = profiles_manifest()
    finally:
        PROFILE_REGISTRY.pop(test_only.id, None)

    assert manifest == {
        "profiles": [
            {"id": "aaa/other", "recipe_version": second.recipe_version},
            {
                "id": UNIQ_SEGMENT_SPEED_V1_ID,
                "recipe_version": UNIQ_SEGMENT_SPEED_V1_RECIPE_VERSION,
            },
        ]
    }


def test_every_approved_profile_gets_its_golden_class_and_target_frame() -> None:
    """All 40 approved ids resolve to their golden class and exact frame."""
    from tests.fixtures.resolution_classes import PROFILE_RESOLUTION_CLASS_GOLDENS

    assert set(PROFILE_RESOLUTION_CLASS_GOLDENS) == set(V080_PROFILE_BLUEPRINTS)
    for profile_id, expected in PROFILE_RESOLUTION_CLASS_GOLDENS.items():
        profile = generate_profile(profile_id)
        resolution_class = map_profile_resolution_class(profile_id)

        assert profile.resolution_class == expected == resolution_class.id
        assert profile.resolution_class_version == RESOLUTION_CLASS_VERSION
        assert profile.target_geometry == Geometry(
            width=resolution_class.width,
            height=resolution_class.height,
        )


def test_recipe_version_and_seed_include_the_resolution_class() -> None:
    """The class and mapping version change the recipe version and derived seed."""
    effects = (_segment_effect(),)
    full = build_profile("calib/color-1", effects, with_resolution_class=True)
    hd = build_profile("calib/audio-3", effects, with_resolution_class=True)

    assert full.resolution_class == FULL_HD_1080x1920.id
    assert hd.resolution_class == HD_720x1280.id
    assert full.recipe_version != hd.recipe_version
    assert full.recipe_version == recipe_version(full.effects, full.id)
    assert full.recipe_version != recipe_version(full.effects)
    canonical = canonical_recipe(full.effects, full.id)
    assert '"resolution_class":"full_hd_1080x1920"' in canonical
    assert f'"resolution_class_version":"{RESOLUTION_CLASS_VERSION}"' in canonical
    assert derive_seed("a" * 64, full.id, full.recipe_version, 0, 0) != derive_seed(
        "a" * 64, hd.id, hd.recipe_version, 0, 0
    )


def test_v080_blueprints_cover_every_approved_profile_without_hash_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every approved id has an explicit blueprint and never draws by hash."""
    from video_uniq_engine.render import profile_families

    def fail(*_: object) -> int:
        raise AssertionError("hash family fallback used for an approved id")

    monkeypatch.setattr(profile_families, "_profile_hash", fail)

    assert len(V080_PROFILE_BLUEPRINTS) == 40
    for profile_id in V080_PROFILE_BLUEPRINTS:
        profile = generate_profile(profile_id)
        assert profile.id == profile_id
        assert profile.effects


def test_admitted_set_keeps_29_families_40_profiles_68_effects_and_9_slots() -> None:
    """The class is a profile attribute, not a family, effect or extra slot."""
    from video_uniq_engine.effects import EFFECT_REGISTRY
    from video_uniq_engine.render.channel_profiles import CHANNEL_SLOTS
    from video_uniq_engine.render.profile_family_data import FAMILIES
    from video_uniq_engine.schemas.profile.models import ProfileFamily

    approved = [family for family in FAMILIES if family.status == "approved"]

    assert len(approved) == 29
    assert len(V080_PROFILE_BLUEPRINTS) == 40
    assert len(EFFECT_REGISTRY) == 68
    assert len(CHANNEL_SLOTS) == 9
    assert "resolution_class" not in ProfileFamily.model_fields
    assert all(not hasattr(family, "resolution_class") for family in FAMILIES)


def _class_media(width: int, height: int, rotation: int = 0) -> MediaInfo:
    """Build a source description of the requested size and rotation."""
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=2.0,
        width=width,
        height=height,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=2.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        rotation=rotation,
    )


@pytest.mark.parametrize(
    ("width", "height", "rotation"),
    [
        (720, 1280, 0),
        (1080, 1920, 0),
        (240, 320, 90),
        (1920, 1080, 0),
        (321, 241, 0),
    ],
)
@pytest.mark.parametrize("profile_id", ["calib/color-1", "calib/audio-3"])
def test_plan_profile_normalizes_any_source_to_the_class_frame(
    width: int,
    height: int,
    rotation: int,
    profile_id: str,
) -> None:
    """Scale-to-cover plus crop yields exactly the class frame without pad."""
    from video_uniq_engine.render.planning import plan_profile

    profile = build_profile(
        profile_id,
        (_segment_effect(),),
        with_resolution_class=True,
    )
    target = profile.target_geometry
    assert target is not None

    plan = plan_profile(_class_media(width, height, rotation), profile, 42, "8.0.0")

    prefix = plan.plans[0]
    graph = prefix.filter_complex or ""
    assert prefix.geometry == target
    assert plan.plans[-1].geometry == target
    assert plan.qc_profile.expected_geometry == target
    assert f"scale={target.width}:{target.height}:force_original_aspect_ratio=increase" in graph
    assert f"crop={target.width}:{target.height}" in graph
    assert "pad=" not in graph
    assert "force_original_aspect_ratio=decrease" not in graph
    assert "letterbox" not in graph


def test_class_profiles_accept_an_odd_source_through_normalization() -> None:
    """A class profile guarantees an even frame, so an odd source is allowed."""
    from video_uniq_engine.render.profiles import profile_normalizes_geometry
    from video_uniq_engine.render.validate import validate_source

    profile = build_profile(
        "calib/color-1",
        (_segment_effect(),),
        with_resolution_class=True,
    )
    source = _class_media(321, 241)

    assert profile_normalizes_geometry(profile) is True
    validate_source(source, allow_odd=profile_normalizes_geometry(profile))


def test_class_prefix_splits_the_stage_output_for_multi_branch_effects() -> None:
    """A prefix label consumed by many branches gets one explicit split."""
    import re

    from video_uniq_engine.effects import compose_filter
    from video_uniq_engine.render.planning import plan_profile

    profile = build_profile(
        "calib/color-1",
        (_segment_effect(),),
        with_resolution_class=True,
    )

    plan = plan_profile(_class_media(320, 240), profile, 42, "8.0.0")
    graph = compose_filter(plan.plans, has_audio=True)

    assert re.search(r"\[vstage0\]split=\d+", graph)
    assert graph.index("[vstage0]split=") < graph.index("trim=start=")


@pytest.mark.parametrize(("width", "height"), [(240, 320), (1920, 1080)])
def test_class_prepass_crops_the_source_frame_before_the_class_prefix(
    width: int,
    height: int,
) -> None:
    """The DCT pipe stays in source space; only the prefix covers the class frame."""
    from video_uniq_engine.render.planning import plan_profile

    profile = generate_profile("calib/cascade-all-no-edge-27")
    plan = plan_profile(_class_media(width, height), profile, 42, "8.0.0")

    assert profile.resolution_class == FULL_HD_1080x1920.id
    assert plan.prepass_dct is not None
    assert (plan.prepass_dct.width, plan.prepass_dct.height) == (width, height)
    assert plan.plans[0].geometry == Geometry(width=1080, height=1920)
    assert plan.plans[1].geometry == Geometry(width=1080, height=1920)
    assert plan.qc_profile.expected_geometry == Geometry(width=1080, height=1920)
