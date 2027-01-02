"""Unit tests for the versioned, deterministic resolution-class mapping."""

from __future__ import annotations

from collections import Counter

import pytest
from tests.fixtures.resolution_classes import (
    CHANNEL_RESOLUTION_CLASS_GOLDENS,
    PROFILE_RESOLUTION_CLASS_GOLDENS,
)

from video_uniq_engine.render.profile_families import V080_PROFILE_BLUEPRINTS
from video_uniq_engine.render.resolution_class import (
    RESOLUTION_CLASS_SALT,
    RESOLUTION_CLASS_VERSION,
    RESOLUTION_CLASSES,
    FULL_HD_1080x1920,
    HD_720x1280,
    map_profile_resolution_class,
)


def test_contract_has_exactly_two_nine_by_sixteen_classes() -> None:
    """Only Full HD and HD exist, both exactly 9:16 and even."""
    assert RESOLUTION_CLASS_VERSION == "resolution-class-v1"
    assert RESOLUTION_CLASS_SALT == "video-uniq-engine/resolution-class/v1:"
    assert (FULL_HD_1080x1920, HD_720x1280) == RESOLUTION_CLASSES
    assert (FULL_HD_1080x1920.width, FULL_HD_1080x1920.height) == (1080, 1920)
    assert (HD_720x1280.width, HD_720x1280.height) == (720, 1280)
    for resolution_class in RESOLUTION_CLASSES:
        assert resolution_class.width * 16 == resolution_class.height * 9
        assert resolution_class.width % 2 == 0
        assert resolution_class.height % 2 == 0


def test_mapping_matches_goldens_for_all_approved_profiles() -> None:
    """Every approved profile id keeps its exact golden class."""
    assert set(PROFILE_RESOLUTION_CLASS_GOLDENS) == set(V080_PROFILE_BLUEPRINTS)
    for profile_id, expected in PROFILE_RESOLUTION_CLASS_GOLDENS.items():
        assert map_profile_resolution_class(profile_id).id == expected


def test_mapping_has_both_classes_with_a_full_hd_majority() -> None:
    """The approved set contains both classes and skews towards Full HD."""
    counts = Counter(
        map_profile_resolution_class(profile_id).id
        for profile_id in PROFILE_RESOLUTION_CLASS_GOLDENS
    )

    assert counts == {"full_hd_1080x1920": 31, "hd_720x1280": 9}
    assert counts["full_hd_1080x1920"] > counts["hd_720x1280"]


def test_mapping_matches_channel_goldens_and_is_stable_for_every_copy() -> None:
    """A channel id, including ``channel/<id>``, always maps to one class."""
    for channel_id, expected in CHANNEL_RESOLUTION_CLASS_GOLDENS.items():
        profile_id = f"channel/{channel_id}"
        first = map_profile_resolution_class(profile_id)
        second = map_profile_resolution_class(profile_id)

        assert first.id == expected
        assert first is second
        assert first.id in {item.id for item in RESOLUTION_CLASSES}


def test_unknown_profile_ids_are_deterministic() -> None:
    """A future external id gets a stable class without an exception table."""
    first = map_profile_resolution_class("external/future-channel-9000")
    second = map_profile_resolution_class("external/future-channel-9000")

    assert first == second
    assert first.id in {"full_hd_1080x1920", "hd_720x1280"}


@pytest.mark.parametrize("profile_id", ["", None, 42])
def test_invalid_profile_ids_are_rejected(profile_id: object) -> None:
    """An empty or non-string id is not a profile and never maps silently."""
    with pytest.raises(ValueError):
        map_profile_resolution_class(profile_id)  # type: ignore[arg-type]
