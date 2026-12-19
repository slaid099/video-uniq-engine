"""Unit tests for deterministic range sampling inside profile families."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.fixtures.profiles import build_family, write_family_evidence

from video_uniq_engine.render import profile_families
from video_uniq_engine.render.profiles import generate_profile
from video_uniq_engine.schemas.job.models import ProfileEffect


@pytest.fixture
def repo_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide an isolated repository root holding an approved evidence file."""
    write_family_evidence(tmp_path)
    monkeypatch.setattr(profile_families, "REPO_ROOT", tmp_path)
    return tmp_path


def test_integer_ranges_are_sampled_as_ints_inside_family_bounds(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Integer min/max pairs stay ints, inside bounds and non-degenerate."""
    del repo_root
    effects = (ProfileEffect(name="crop", params={"crop_min": 10, "crop_max": 50}),)
    monkeypatch.setattr(
        profile_families,
        "FAMILIES",
        (build_family("family/crop", effects=effects),),
    )

    first = generate_profile("browser-42")
    second = generate_profile("browser-43")
    params = first.effects[0].params

    assert isinstance(params["crop_min"], int)
    assert isinstance(params["crop_max"], int)
    assert 10 <= params["crop_min"] < params["crop_max"] <= 50
    assert first.recipe_version != second.recipe_version


@pytest.mark.parametrize(
    "effects",
    [
        (ProfileEffect(name="crop", params={"crop_min": 12, "crop_max": 12}),),
        (
            ProfileEffect(
                name="segment_speed",
                params={
                    "intensity_min": 0.05,
                    "intensity_max": 0.05,
                    "factor_min": 1.0,
                    "factor_max": 1.0,
                },
            ),
        ),
    ],
)
def test_degenerate_point_ranges_are_preserved(
    effects: tuple[ProfileEffect, ...],
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A family with equal min/max keeps the exact point unchanged."""
    del repo_root
    monkeypatch.setattr(
        profile_families,
        "FAMILIES",
        (build_family("family/point", effects=effects),),
    )

    profile = generate_profile("browser-42")

    assert profile.effects[0].params == build_profile_effects(effects)[0].params


def build_profile_effects(
    effects: tuple[ProfileEffect, ...],
) -> tuple[ProfileEffect, ...]:
    """Canonicalize a recipe through the existing profile builder."""
    from video_uniq_engine.render.profiles import build_profile

    return build_profile("family/point", effects).effects
