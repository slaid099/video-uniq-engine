"""Shared pytest fixtures for the engine test suite."""

from __future__ import annotations

import pytest

from tests.fixtures.profiles import (
    TEST_EFFECT_DEFINITION,
    TEST_EFFECT_NAME,
    build_test_profile,
)
from video_uniq_engine.effects import EFFECT_REGISTRY, EffectDefinition
from video_uniq_engine.render.profiles import PROFILE_REGISTRY, Profile


@pytest.fixture
def test_effect(monkeypatch: pytest.MonkeyPatch) -> EffectDefinition:
    """Register the test-only effect for the duration of one test."""
    monkeypatch.setitem(EFFECT_REGISTRY, TEST_EFFECT_NAME, TEST_EFFECT_DEFINITION)
    return TEST_EFFECT_DEFINITION


@pytest.fixture
def test_profile(
    test_effect: EffectDefinition,
    monkeypatch: pytest.MonkeyPatch,
) -> Profile:
    """Register the test-only profile and return its immutable recipe."""
    del test_effect
    profile = build_test_profile()
    monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
    return profile
