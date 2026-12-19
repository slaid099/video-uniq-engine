"""Calibration sweep case loading and profile construction."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import ValidationError

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import Profile, build_profile
from video_uniq_engine.schemas.calibration.models import CalibrationCase, CalibrationCases
from video_uniq_engine.schemas.common.validation import format_validation_error
from video_uniq_engine.schemas.job.models import ProfileEffect

__all__ = ["build_case_profile", "load_cases"]


def load_cases(path: Path) -> tuple[CalibrationCase, ...]:
    """Load, structurally validate and effect-validate a cases document.

    Raises:
        EngineError: ``cases_not_found`` for a missing file,
            ``cases_unreadable`` for an IO error, ``invalid_cases`` for invalid
            JSON or schema violations, and the profile builder's own codes for
            unknown effects or invalid effect parameters.
    """
    if not path.is_file():
        raise EngineError("cases_not_found", f"cases file not found: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EngineError(
            "cases_unreadable",
            f"cannot read cases file: {exc.strerror or exc}",
        ) from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise EngineError("invalid_cases", f"cases document is not valid JSON: {exc.msg}") from exc
    try:
        document = CalibrationCases.model_validate(payload)
    except ValidationError as exc:
        raise EngineError("invalid_cases", format_validation_error(exc)) from exc
    for case in document.cases:
        build_case_profile(case)
    return document.cases


def build_case_profile(case: CalibrationCase) -> Profile:
    """Build an immutable engine profile for one calibration case.

    The id embeds a digest of the case payload so repeated sweeps in one
    process never collide with an earlier recipe that reused the same case id.
    """
    effects = tuple(
        ProfileEffect(name=effect.name, params=effect.params) for effect in case.effects
    )
    recipe = json.dumps(
        [{"name": effect.name, "params": effect.params} for effect in case.effects],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    digest = hashlib.sha256(recipe.encode("utf-8")).hexdigest()[:12]
    return build_profile(f"calibration/{case.id}-{digest}", effects)
