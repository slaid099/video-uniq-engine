"""Unit tests for the profile family admission schema contract."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from tests.fixtures.profiles import SEGMENT_SPEED_FAMILY_EFFECTS, build_family

from video_uniq_engine.schemas.profile.models import ProfileFamily


def test_profile_family_stores_status_evidence_and_budget() -> None:
    """A valid family keeps its immutable metadata and effect ranges."""
    family = build_family(
        "family/segment",
        status="candidate",
        evidence="calibration/reports/report.json",
        budget=1.25,
        description="calm segment speed",
    )

    assert family.id == "family/segment"
    assert family.status == "candidate"
    assert family.evidence == "calibration/reports/report.json"
    assert family.budget == 1.25
    assert family.description == "calm segment speed"
    assert family.effects == SEGMENT_SPEED_FAMILY_EFFECTS
    with pytest.raises(ValidationError):
        family.status = "approved"  # type: ignore[misc]


@pytest.mark.parametrize("status", ["draft", "rejected", ""])
def test_profile_family_rejects_unknown_status(status: str) -> None:
    """Only candidate and approved admission states exist."""
    with pytest.raises(ValidationError):
        ProfileFamily(
            id="family/bad",
            effects=SEGMENT_SPEED_FAMILY_EFFECTS,
            status=status,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("budget", [-0.01, float("nan"), float("inf")])
def test_profile_family_rejects_invalid_budget(budget: float) -> None:
    """The distortion budget is finite and non-negative."""
    with pytest.raises(ValidationError):
        build_family("family/budget", budget=budget)


def test_profile_family_rejects_blank_id_and_unknown_fields() -> None:
    """Family ids are non-blank and the schema forbids stray fields."""
    with pytest.raises(ValidationError):
        build_family("   ")
    with pytest.raises(ValidationError):
        ProfileFamily(
            id="family/extra",
            effects=SEGMENT_SPEED_FAMILY_EFFECTS,
            status="candidate",
            extra_field=True,
        )
