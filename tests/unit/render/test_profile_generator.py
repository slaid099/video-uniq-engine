"""Unit tests for deterministic profile generation and family selection."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.profiles import (
    build_family,
    segment_family_effects,
    write_family_evidence,
)

from video_uniq_engine.exceptions import EngineError, is_retryable
from video_uniq_engine.render import profile_families
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import (
    PRODUCTION_PROFILES,
    PROFILE_REGISTRY,
    UNIQ_SEGMENT_SPEED_V1_ID,
    build_profile,
    generate_profile,
    recipe_version,
    register_production_profiles,
    resolve_profile,
)
from video_uniq_engine.render.seed import derive_seed
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.profile.models import ProfileFamily

UNIQ_RECIPE_VERSION = "ae0f474f50bab26d19440b6977cac8db75a885e3c7282c0460b1f47a0b457ab9"


@pytest.fixture
def repo_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide an isolated repository root holding an approved evidence file."""
    write_family_evidence(tmp_path)
    monkeypatch.setattr(profile_families, "REPO_ROOT", tmp_path)
    return tmp_path


def _expected_index(profile_id: str, count: int) -> int:
    digest = hashlib.sha256(profile_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % count


def _bounds(family: ProfileFamily) -> tuple[Any, Any]:
    params = family.effects[0].params
    return params["intensity_min"], params["intensity_max"]


def _effect_range(profile: Any) -> tuple[Any, Any]:
    params = profile.effects[0].params
    return params["intensity_min"], params["intensity_max"]


def _media() -> MediaInfo:
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=2.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=2.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )


def test_generated_profile_is_deterministic_and_within_family_bounds(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One id always yields one valid profile with ranges inside the family."""
    del repo_root
    family = build_family()
    monkeypatch.setattr(profile_families, "FAMILIES", (family,))

    first = generate_profile("browser-42")
    second = generate_profile("browser-42")

    assert first == second
    assert first.id == "browser-42"
    assert [effect.name for effect in first.effects] == ["segment_speed"]
    params = first.effects[0].params
    assert 0.04 <= params["intensity_min"] <= params["intensity_max"] <= 0.08
    assert 0.96 <= params["factor_min"] <= params["factor_max"] <= 1.04
    assert params["distribution"] == "uniform"
    assert first.recipe_version == recipe_version(first.effects, first.id)
    assert build_profile(first.id, first.effects, with_resolution_class=True) == first


def test_different_ids_change_profile_recipe_and_seed(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two external ids from one family get different ranges and seeds."""
    del repo_root
    monkeypatch.setattr(profile_families, "FAMILIES", (build_family(),))

    first = generate_profile("browser-42")
    second = generate_profile("browser-43")

    assert first.id != second.id
    assert first.recipe_version != second.recipe_version
    assert derive_seed("a" * 64, first.id, first.recipe_version, 0, 0) != derive_seed(
        "a" * 64, second.id, second.recipe_version, 0, 0
    )


def test_sha256_selects_family_independent_of_registry_order(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Selection uses sha256 over id-sorted families, never insertion order."""
    del repo_root
    left = build_family("family/a", effects=segment_family_effects(0.01, 0.02, 0.95, 0.99))
    right = build_family("family/b", effects=segment_family_effects(0.5, 0.6, 1.1, 1.2))
    families = (left, right)
    monkeypatch.setattr(profile_families, "FAMILIES", families)
    seen: set[str] = set()
    for index in range(30):
        profile_id = f"browser-{index}"
        profile = generate_profile(profile_id)
        low, high = _effect_range(profile)
        expected = families[_expected_index(profile_id, 2)]
        expected_low, expected_high = _bounds(expected)
        assert expected_low <= low <= high <= expected_high
        seen.add(expected.id)
    assert seen == {"family/a", "family/b"}


def test_family_selection_ignores_registry_order(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reversing FAMILIES gives the same generated profile for every id."""
    del repo_root
    left = build_family("family/a", effects=segment_family_effects(0.01, 0.02, 0.95, 0.99))
    right = build_family("family/b", effects=segment_family_effects(0.5, 0.6, 1.1, 1.2))
    monkeypatch.setattr(profile_families, "FAMILIES", (left, right))
    forward = [generate_profile(f"browser-{index}") for index in range(6)]
    monkeypatch.setattr(profile_families, "FAMILIES", (right, left))
    backward = [generate_profile(f"browser-{index}") for index in range(6)]

    assert forward == backward


def test_explicit_profiles_take_priority_over_generation(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production and registered profiles beat generated external ids."""
    del repo_root
    monkeypatch.setattr(profile_families, "FAMILIES", (build_family(),))
    register_production_profiles()
    explicit = build_profile("browser-42", segment_family_effects(0.1, 0.2, 0.9, 1.1))
    monkeypatch.setitem(PROFILE_REGISTRY, explicit.id, explicit)

    assert resolve_profile(UNIQ_SEGMENT_SPEED_V1_ID) == PRODUCTION_PROFILES[0]
    assert resolve_profile(UNIQ_SEGMENT_SPEED_V1_ID).recipe_version == UNIQ_RECIPE_VERSION
    assert resolve_profile(explicit.id) == explicit


def test_candidate_only_family_is_available_only_to_stand_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production refuses candidates; allow_candidates selects them internally."""
    monkeypatch.setattr(profile_families, "FAMILIES", ())
    with pytest.raises(EngineError) as empty:
        generate_profile("browser-42", allow_candidates=True)
    assert empty.value.code == "profile_not_calibrated"

    candidate = build_family("family/candidate", status="candidate", evidence="")
    monkeypatch.setattr(profile_families, "FAMILIES", (candidate,))
    with pytest.raises(EngineError) as production:
        resolve_profile("browser-42")
    assert production.value.code == "profile_not_calibrated"

    stand = generate_profile("browser-42", allow_candidates=True)
    assert stand.id == "browser-42"
    assert 0.04 <= stand.effects[0].params["intensity_min"] <= 0.08


def test_allow_candidates_uses_all_id_sorted_families(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Candidates plus approved families are selected deterministically by id."""
    del repo_root
    candidate = build_family(
        "family/a",
        status="candidate",
        evidence="",
        effects=segment_family_effects(0.01, 0.02, 0.95, 0.99),
    )
    approved = build_family("family/b", effects=segment_family_effects(0.5, 0.6, 1.1, 1.2))
    families = (candidate, approved)
    monkeypatch.setattr(profile_families, "FAMILIES", families)
    selected: set[str] = set()
    for index in range(30):
        profile_id = f"stand-{index}"
        profile = generate_profile(profile_id, allow_candidates=True)
        expected = families[_expected_index(profile_id, 2)]
        low, high = _effect_range(profile)
        expected_low, expected_high = _bounds(expected)
        assert expected_low <= low <= high <= expected_high
        selected.add(expected.id)
        production = generate_profile(profile_id)
        assert 0.5 <= _effect_range(production)[0] <= 0.6
    assert selected == {"family/a", "family/b"}
    first = generate_profile("stand-0", allow_candidates=True)
    monkeypatch.setattr(profile_families, "FAMILIES", (approved, candidate))
    assert generate_profile("stand-0", allow_candidates=True) == first


@pytest.mark.parametrize(
    "profile_id",
    [
        "",
        " ",
        "browser 42",
        "café-42",
        "a..b",
        "a//b",
        "/browser",
        "browser/",
        "browser/./42",
        "a" * 129,
        "a\\b",
        "browser\n42",
    ],
)
def test_invalid_external_ids_are_rejected(
    profile_id: str,
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Malformed ids fail validation before generation and family lookup."""
    del repo_root
    monkeypatch.setattr(profile_families, "FAMILIES", (build_family(),))
    with pytest.raises(EngineError) as resolved:
        resolve_profile(profile_id)
    with pytest.raises(EngineError) as generated:
        generate_profile(profile_id)

    assert resolved.value.code == "invalid_job"
    assert resolved.value.step == "validate"
    assert generated.value.code == "invalid_job"


@pytest.mark.parametrize("profile_id", ["12345", "browser-42", "tenant/device-7"])
def test_valid_external_ids_without_approved_family_are_not_calibrated(
    profile_id: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty or candidate-only registries fail with a permanent typed error."""
    monkeypatch.setattr(profile_families, "FAMILIES", ())
    with pytest.raises(EngineError) as resolved:
        resolve_profile(profile_id)
    assert resolved.value.code == "profile_not_calibrated"
    assert resolved.value.step == "validate"
    with pytest.raises(EngineError) as generated:
        generate_profile(profile_id)
    assert generated.value.code == "profile_not_calibrated"
    assert is_retryable("profile_not_calibrated") is False


def test_render_seed_changes_points_but_not_recipe_version(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Derived or explicit render seed keeps the profile while varying draws."""
    del repo_root
    monkeypatch.setattr(profile_families, "FAMILIES", (build_family(),))
    profile = generate_profile("browser-42")
    media = _media()

    first = plan_profile(media, profile, seed=101, version="7.0.2")
    second = plan_profile(media, profile, seed=101, version="7.0.2")
    other = plan_profile(media, profile, seed=202, version="7.0.2")

    assert first.segments == second.segments
    assert first.segments != other.segments
    assert profile.recipe_version == generate_profile("browser-42").recipe_version
