"""Unit tests for profile registration and deterministic recipe versions."""

from __future__ import annotations

import pytest
from tests.fixtures.profiles import TEST_EFFECT_NAME

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import (
    LEGACY_PROFILE_ID,
    PRODUCTION_PROFILES,
    PROFILE_REGISTRY,
    UNIQ_OVERLAY_V1_ID,
    UNIQ_SEGMENT_SPEED_V1_ID,
    Profile,
    build_profile,
    canonical_recipe,
    profile_from_job,
    profiles_manifest,
    recipe_version,
    register_production_profiles,
    register_profile,
    resolve_profile,
)
from video_uniq_engine.schemas.job.models import Job, ProfileEffect

UNIQ_SEGMENT_SPEED_V1_RECIPE_VERSION = (
    "460a14ae91839aa7c0fb1b636fa83685bcc558342ae3c0b2d21ef221ac0d48c6"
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
    assert isinstance(profile, Profile)


def test_production_profile_has_a_stable_recipe_version() -> None:
    """The uniq profile is the documented segment-speed recipe and nothing else."""
    register_production_profiles()
    profile = resolve_profile(UNIQ_SEGMENT_SPEED_V1_ID)

    assert profile.recipe_version == UNIQ_SEGMENT_SPEED_V1_RECIPE_VERSION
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
    assert build_profile(profile.id, profile.effects) == profile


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
