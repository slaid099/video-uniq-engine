"""Profile family registry, admission gate and deterministic profile generation.

A family describes calibrated effect ranges and an evidence-backed budget.
Production generation hashes an external ``profile_id`` with SHA-256 to pick
one approved family, then samples a deterministic sub-range for every
``*_min``/``*_max`` pair inside the family bounds. The render seed (derived or
explicit) keeps choosing concrete points inside those ranges, so a profile and
its ``recipe_version`` depend only on the profile id and the family set.
"""

from __future__ import annotations

import hashlib
import random
import re
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profile_family_data import FAMILIES
from video_uniq_engine.render.profile_family_v050 import (
    V050_COMBINED_AUDIO_EFFECTS,
    V050_PROFILE_BLUEPRINTS,
)
from video_uniq_engine.render.profile_family_v060 import V060_PROFILE_BLUEPRINTS
from video_uniq_engine.render.profile_family_v070 import V070_PROFILE_BLUEPRINTS
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.profile.models import ProfileFamily

if TYPE_CHECKING:
    from video_uniq_engine.render.profiles import Profile

__all__ = [
    "FAMILIES",
    "REPO_ROOT",
    "generate_profile",
    "is_reserved_profile_id",
    "validate_external_profile_id",
    "validate_families",
    "validate_profile_family",
]

_VALID_PROFILE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
_RESERVED_PREFIXES = ("legacy/", "uniq/")
_EVIDENCE_ROOTS = ("calibration", "reports")

REPO_ROOT = Path(__file__).resolve().parents[3]
_PACKAGE_ROOT = Path(__file__).resolve().parents[1]


def validate_external_profile_id(profile_id: str) -> None:
    """Reject an external id outside the documented safe identifier contract."""
    if not isinstance(profile_id, str) or _VALID_PROFILE_ID.fullmatch(profile_id) is None:
        raise _invalid_profile_id(profile_id)
    if ".." in profile_id or any(part in {"", "."} for part in profile_id.split("/")):
        raise _invalid_profile_id(profile_id)


def is_reserved_profile_id(profile_id: str) -> bool:
    """Return whether the id belongs to an explicitly registered namespace."""
    return profile_id.startswith(_RESERVED_PREFIXES)


def validate_profile_family(
    family: ProfileFamily,
    *,
    repo_root: Path | None = None,
) -> tuple[ProfileEffect, ...]:
    """Validate one family's recipe and its declared calibration evidence file.

    Approved families always require evidence; a non-empty candidate evidence
    path is checked too. An evidence-less synthetic candidate remains usable
    only through the stand API so generator unit tests can exercise sampling.
    """
    # Candidate evidence is optional for synthetic stand tests, but once set it
    # must resolve to a real committed calibration report.
    effects = _canonical_effects(family)
    if family.status == "approved" or family.evidence:
        _validate_evidence(family, _default_repo_root() if repo_root is None else repo_root)
    return effects


def _default_repo_root() -> Path:
    """Resolve evidence from a checkout or package data in an installed wheel."""
    for root in (REPO_ROOT, _PACKAGE_ROOT):
        if (root / "calibration" / "reports").is_dir():
            return root
    return REPO_ROOT


def validate_families(
    families: Sequence[ProfileFamily] | None = None,
    *,
    repo_root: Path | None = None,
) -> None:
    """Validate a family collection, rejecting duplicate ids and gate failures."""
    selected = FAMILIES if families is None else tuple(families)
    _reject_duplicate_ids(selected)
    for family in selected:
        validate_profile_family(family, repo_root=repo_root)


def generate_profile(profile_id: str, *, allow_candidates: bool = False) -> Profile:
    """Generate a deterministic profile for a valid external id.

    Production callers keep ``allow_candidates=False`` and can only use
    ``approved`` families. The calibration stand may pass
    ``allow_candidates=True`` to also select from ``candidate`` families.
    """
    validate_external_profile_id(profile_id)
    families = _eligible_families(allow_candidates)
    if not families:
        raise _not_calibrated(profile_id)
    _reject_duplicate_ids(families)
    validated = [(family, validate_profile_family(family)) for family in families]
    blueprint = V050_PROFILE_BLUEPRINTS.get(profile_id)
    if blueprint is None:
        blueprint = V060_PROFILE_BLUEPRINTS.get(profile_id)
    if blueprint is None:
        blueprint = V070_PROFILE_BLUEPRINTS.get(profile_id)
    if blueprint is not None:
        return _generate_blueprint(profile_id, blueprint, validated)
    family, effects = validated[_profile_hash(profile_id) % len(validated)]
    from video_uniq_engine.render.profiles import build_profile

    return build_profile(profile_id, _sample_effects(profile_id, family.id, effects))


def _generate_blueprint(
    profile_id: str,
    family_ids: Sequence[str],
    validated: Sequence[tuple[ProfileFamily, tuple[ProfileEffect, ...]]],
) -> Profile:
    """Build a pinned profile from its explicit family blueprint."""
    from video_uniq_engine.render.profiles import build_profile

    by_id = {family.id: (family, effects) for family, effects in validated}
    if any(family_id not in by_id for family_id in family_ids):
        raise _not_calibrated(profile_id)
    chosen = [by_id[family_id] for family_id in family_ids]
    if len(chosen) == 1:
        family, effects = chosen[0]
        return build_profile(profile_id, _sample_effects(profile_id, family.id, effects))
    effects = tuple(
        V050_COMBINED_AUDIO_EFFECTS.get(family.id, effect)
        for family, family_effects in chosen
        for effect in family_effects
    )
    return build_profile(profile_id, effects)


def _eligible_families(allow_candidates: bool) -> tuple[ProfileFamily, ...]:
    """Return eligible families sorted by id, ignoring insertion order."""
    selected = (
        FAMILIES
        if allow_candidates
        else tuple(family for family in FAMILIES if family.status == "approved")
    )
    return tuple(sorted(selected, key=lambda family: family.id))


def _reject_duplicate_ids(families: Sequence[ProfileFamily]) -> None:
    ids = [family.id for family in families]
    if len(set(ids)) != len(ids):
        raise EngineError("invalid_job", "duplicate profile family id", "validate")


def _canonical_effects(family: ProfileFamily) -> tuple[ProfileEffect, ...]:
    from video_uniq_engine.render.profiles import build_profile

    try:
        return build_profile(family.id, family.effects).effects
    except EngineError as exc:
        raise EngineError(
            exc.code,
            f"profile family {family.id}: {exc.message}",
            exc.step,
        ) from exc


def _validate_evidence(family: ProfileFamily, repo_root: Path) -> None:
    value = family.evidence
    if not value or value != value.strip() or "\\" in value:
        raise _gate_error(family, "family requires a relative evidence path")
    parsed = PurePosixPath(value)
    if (
        parsed.is_absolute()
        or ".." in parsed.parts
        or parsed.parts[: len(_EVIDENCE_ROOTS)] != _EVIDENCE_ROOTS
        or len(parsed.parts) <= len(_EVIDENCE_ROOTS)
    ):
        raise _gate_error(family, "evidence must live under calibration/reports/")
    reports = (repo_root / "calibration" / "reports").resolve()
    candidate = (repo_root / parsed).resolve()
    if not candidate.is_relative_to(reports):
        raise _gate_error(family, "evidence must stay inside calibration/reports/")
    if not candidate.is_file():
        raise _gate_error(family, f"evidence file not found: {family.evidence}")


def _gate_error(family: ProfileFamily, message: str) -> EngineError:
    return EngineError("invalid_job", f"profile family {family.id}: {message}", "validate")


def _profile_hash(profile_id: str) -> int:
    digest = hashlib.sha256(profile_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def _not_calibrated(profile_id: str) -> EngineError:
    return EngineError(
        "profile_not_calibrated",
        f"profile {profile_id} has no approved calibration family",
        "validate",
    )


def _invalid_profile_id(profile_id: object) -> EngineError:
    return EngineError("invalid_job", f"invalid profile id: {profile_id!r}", "validate")


def _sample_effects(
    profile_id: str,
    family_id: str,
    effects: Sequence[ProfileEffect],
) -> tuple[ProfileEffect, ...]:
    return tuple(
        ProfileEffect(
            name=effect.name,
            params=_sample_params(
                _effect_rng(profile_id, family_id, effect.name),
                effect.params,
            ),
        )
        for effect in effects
    )


def _effect_rng(profile_id: str, family_id: str, effect_name: str) -> random.Random:
    material = "\n".join((profile_id, family_id, effect_name)).encode("utf-8")
    seed = int.from_bytes(hashlib.sha256(material).digest()[:8], "big")
    return random.Random(seed)


def _sample_params(rng: random.Random, params: dict[str, Any]) -> dict[str, Any]:
    sampled = dict(params)
    low_keys = sorted(key for key in params if key.endswith("_min") and f"{key[:-4]}_max" in params)
    for low_key in low_keys:
        high_key = f"{low_key[:-4]}_max"
        low = params[low_key]
        high = params[high_key]
        if _is_int(low) and _is_int(high):
            sampled[low_key], sampled[high_key] = _sample_int_range(rng, low, high)
        elif isinstance(low, int | float) and isinstance(high, int | float):
            sampled[low_key], sampled[high_key] = _sample_float_range(rng, low, high)
    return sampled


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _sample_float_range(
    rng: random.Random,
    low: float,
    high: float,
) -> tuple[float, float]:
    if low >= high:
        return low, high
    width = rng.uniform(0.2, 0.6)
    offset = rng.uniform(0.0, 1.0 - width)
    span = high - low
    new_low = min(max(round(low + span * offset, 6), low), high)
    new_high = min(max(round(low + span * (offset + width), 6), new_low), high)
    if new_low == new_high:
        return low, high
    return new_low, new_high


def _sample_int_range(
    rng: random.Random,
    low: int,
    high: int,
) -> tuple[int, int]:
    if low >= high:
        return low, high
    width = rng.uniform(0.2, 0.6)
    offset = rng.uniform(0.0, 1.0 - width)
    span = high - low
    new_low = min(max(low + round(span * offset), low), high)
    new_high = min(max(new_low + round(span * width), new_low), high)
    if new_low == new_high:
        if new_high < high:
            new_high += 1
        elif new_low > low:
            new_low -= 1
    return new_low, new_high
