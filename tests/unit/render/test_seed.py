"""Unit tests for the engine-derived production seed."""

from __future__ import annotations

from video_uniq_engine.render.seed import derive_seed


def _seed(
    *,
    source_sha256: str = "a" * 64,
    profile: str = "test/profile",
    recipe_version: str = "b" * 64,
    copy_index: int = 3,
    attempt: int = 1,
) -> int:
    """Derive a seed from a complete tuple with optional overrides."""
    return derive_seed(source_sha256, profile, recipe_version, copy_index, attempt)


def test_same_tuple_always_gives_the_same_seed() -> None:
    """The seed is a pure function of the production request tuple."""
    assert _seed() == _seed()


def test_another_attempt_changes_the_seed() -> None:
    """Every attempt renders a different deterministic seed."""
    assert _seed(attempt=1) != _seed(attempt=2)


def test_every_tuple_component_changes_the_seed() -> None:
    """Source, profile, recipe and copy index all participate in the seed."""
    baseline = _seed()

    assert _seed(source_sha256="c" * 64) != baseline
    assert _seed(profile="test/other") != baseline
    assert _seed(recipe_version="d" * 64) != baseline
    assert _seed(copy_index=4) != baseline


def test_seed_is_an_unsigned_64_bit_value() -> None:
    """The digest prefix fits the documented integer seed range."""
    seed = _seed()

    assert 0 <= seed < 2**64
