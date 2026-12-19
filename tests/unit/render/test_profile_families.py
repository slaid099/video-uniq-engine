"""Unit tests for profile family admission gate and namespace rules."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.fixtures.profiles import (
    FAMILY_EVIDENCE_PATH,
    build_family,
    write_family_evidence,
)

from video_uniq_engine.exceptions import EngineError, is_retryable
from video_uniq_engine.render import profile_families
from video_uniq_engine.render.profiles import generate_profile, resolve_profile
from video_uniq_engine.schemas.job.models import ProfileEffect


@pytest.fixture
def repo_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide an isolated repository root holding an approved evidence file."""
    write_family_evidence(tmp_path)
    monkeypatch.setattr(profile_families, "REPO_ROOT", tmp_path)
    return tmp_path


@pytest.mark.parametrize("profile_id", ["uniq/unknown", "legacy/foo"])
def test_reserved_namespaces_require_explicit_registration(profile_id: str) -> None:
    """Unknown reserved ids stay permanent unknown_profile errors."""
    with pytest.raises(EngineError) as excinfo:
        resolve_profile(profile_id)

    assert excinfo.value.code == "unknown_profile"
    assert is_retryable(excinfo.value.code) is False


def test_invalid_id_with_families_stays_invalid_job(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Even with an approved family, malformed ids stay invalid_job."""
    del repo_root
    monkeypatch.setattr(profile_families, "FAMILIES", (build_family(),))
    with pytest.raises(EngineError) as excinfo:
        generate_profile("bad id")
    assert excinfo.value.code == "invalid_job"


def test_gate_rejects_approved_family_without_valid_evidence(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_root: Path,
) -> None:
    """Approved families need an existing relative calibration report."""
    del repo_root
    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")
    families = [
        build_family("family/empty", evidence=""),
        build_family("family/blank", evidence="   "),
        build_family("family/missing", evidence="calibration/reports/missing.json"),
        build_family("family/escape", evidence="calibration/reports/../outside.json"),
        build_family("family/outside", evidence="calibration/cases/smoke.json"),
        build_family("family/absolute", evidence=str(outside)),
        build_family("family/backslash", evidence="calibration\\reports\\report.json"),
        build_family("family/dir", evidence="calibration/reports"),
    ]
    for family in families:
        monkeypatch.setattr(profile_families, "FAMILIES", (family,))
        with pytest.raises(EngineError) as excinfo:
            generate_profile("browser-42")
        assert excinfo.value.code == "invalid_job"
        assert family.id in excinfo.value.message


@pytest.mark.parametrize(
    ("effects", "code"),
    [
        ((ProfileEffect(name="segment_speed", params={"intensity_min": 0.0}),), "invalid_job"),
        ((ProfileEffect(name="missing/effect", params={}),), "unknown_effect"),
        (
            (
                ProfileEffect(name="segment_speed"),
                ProfileEffect(name="segment_speed"),
            ),
            "invalid_job",
        ),
    ],
)
def test_gate_rejects_invalid_effects(
    effects: tuple[ProfileEffect, ...],
    code: str,
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An approved family with broken effects fails at the gate."""
    del repo_root
    family = build_family("family/broken", effects=effects)
    monkeypatch.setattr(profile_families, "FAMILIES", (family,))

    with pytest.raises(EngineError) as generated:
        generate_profile("browser-42")

    assert generated.value.code == code


def test_gate_rejects_empty_effects_and_bad_candidates(
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty recipes and invalid candidate recipes never enter a profile."""
    del repo_root
    empty = build_family("family/empty", effects=())
    monkeypatch.setattr(profile_families, "FAMILIES", (empty,))
    with pytest.raises(EngineError) as production:
        generate_profile("browser-42")
    assert production.value.code == "invalid_job"
    with pytest.raises(EngineError) as stand:
        generate_profile("browser-42", allow_candidates=True)
    assert stand.value.code == "invalid_job"

    candidate = build_family(
        "family/candidate",
        status="candidate",
        evidence="",
        effects=(ProfileEffect(name="segment_speed", params={"intensity_min": 0.0}),),
    )
    monkeypatch.setattr(profile_families, "FAMILIES", (candidate,))
    with pytest.raises(EngineError) as invalid_candidate:
        generate_profile("browser-42", allow_candidates=True)
    assert invalid_candidate.value.code == "invalid_job"


def test_validate_families_rejects_duplicates_and_accepts_valid_set(
    repo_root: Path,
) -> None:
    """Collection validation checks the whole registry for duplicate ids."""
    family = build_family()
    profile_families.validate_families((family,), repo_root=repo_root)
    with pytest.raises(EngineError) as duplicate:
        profile_families.validate_families((family, family), repo_root=repo_root)
    assert duplicate.value.code == "invalid_job"


def test_validate_profile_family_returns_canonical_effects(repo_root: Path) -> None:
    """Gate validation canonicalizes defaults through build_profile."""
    family = build_family(
        effects=(ProfileEffect(name="segment_speed", params={"intensity_min": 0.04}),),
    )
    effects = profile_families.validate_profile_family(family, repo_root=repo_root)

    assert effects[0].params["intensity_max"] == 0.08
    assert effects[0].params["distribution"] == "uniform"
    assert family.evidence == FAMILY_EVIDENCE_PATH


def test_generate_profile_rejects_invalid_id_before_family_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Malformed ids fail validation before the empty-registry check."""
    monkeypatch.setattr(profile_families, "FAMILIES", ())
    with pytest.raises(EngineError) as excinfo:
        generate_profile("../bad")
    assert excinfo.value.code == "invalid_job"
