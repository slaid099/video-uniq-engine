"""Unit tests for profile registration and deterministic recipe versions."""

from __future__ import annotations

import pytest
from tests.fixtures.profiles import TEST_EFFECT_NAME

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import (
    LEGACY_PROFILE_ID,
    PROFILE_REGISTRY,
    Profile,
    build_profile,
    canonical_recipe,
    profile_from_job,
    recipe_version,
    register_profile,
    resolve_profile,
)
from video_uniq_engine.schemas.job.models import Job, ProfileEffect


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
            resolve_profile("test/missing")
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
