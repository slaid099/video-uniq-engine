"""Explicit engine-owned profiles and their deterministic recipe versions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from pydantic import ValidationError

from video_uniq_engine.effects import EFFECT_REGISTRY, EffectContext
from video_uniq_engine.effects.overlay_manifest import load_overlay_manifest
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.channel_profiles import assemble_channel_profile
from video_uniq_engine.render.profile_families import (
    V080_PROFILE_BLUEPRINTS,
    generate_profile,
    is_reserved_profile_id,
    validate_external_profile_id,
)
from video_uniq_engine.render.recipe import canonical_recipe, recipe_version
from video_uniq_engine.render.resolution_class import (
    RESOLUTION_CLASS_VERSION,
    map_profile_resolution_class,
)
from video_uniq_engine.schemas.common.validation import format_validation_error
from video_uniq_engine.schemas.job.models import Job, ProfileEffect
from video_uniq_engine.schemas.media.assets import OverlayAssetPool
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.profile.models import Profile
from video_uniq_engine.schemas.qc.models import Geometry

__all__ = [
    "LEGACY_PROFILE_ID",
    "PRODUCTION_PROFILES",
    "PROFILE_REGISTRY",
    "UNIQ_OVERLAY_V1_ID",
    "UNIQ_SEGMENT_SPEED_V1_ID",
    "V080_PROFILE_BLUEPRINTS",
    "Profile",
    "build_profile",
    "build_stage_context",
    "canonical_recipe",
    "generate_profile",
    "prepare_overlay_manifest",
    "profile_from_job",
    "profile_normalizes_geometry",
    "profiles_manifest",
    "recipe_version",
    "register_production_profiles",
    "register_profile",
    "resolve_profile",
    "attach_resolution_class",
]

LEGACY_PROFILE_ID = "legacy/job-v1"
UNIQ_SEGMENT_SPEED_V1_ID = "uniq/segment-speed-v1"
UNIQ_OVERLAY_V1_ID = "uniq/overlay-v1"


PROFILE_REGISTRY: dict[str, Profile] = {}


def build_profile(
    profile_id: str,
    effects: Sequence[ProfileEffect],
    *,
    with_resolution_class: bool = False,
) -> Profile:
    """Validate a recipe and build an immutable profile.

    ``with_resolution_class`` attaches the deterministic class frame and folds
    it into ``recipe_version``. Production resolution paths (generated,
    channel and explicit production profiles) enable it; a bare recipe keeps
    the legacy effects-only version.

    Raises:
        EngineError: ``unknown_effect`` for an unregistered name and
            ``invalid_job`` for an empty recipe, duplicate effects or
            parameters outside the effect's typed contract.
    """
    if not profile_id:
        raise EngineError("invalid_job", "profile id must not be empty", "validate")
    if not effects:
        raise EngineError("invalid_job", f"profile {profile_id} has no effects", "validate")
    names = [effect.name for effect in effects]
    if len(set(names)) != len(names):
        raise EngineError("invalid_job", f"profile {profile_id} duplicates an effect", "validate")
    canonical = tuple(_canonical_effect(effect) for effect in effects)
    profile = Profile(
        id=profile_id,
        recipe_version=recipe_version(canonical),
        effects=canonical,
    )
    return attach_resolution_class(profile) if with_resolution_class else profile


def attach_resolution_class(profile: Profile) -> Profile:
    """Return ``profile`` with its deterministic class, class version and frame.

    The class is derived from the profile id only, so every copy of a channel
    and every rebuild of an approved profile keeps the same target geometry.
    """
    resolution_class = map_profile_resolution_class(profile.id)
    return replace(
        profile,
        recipe_version=recipe_version(profile.effects, profile.id),
        resolution_class=resolution_class.id,
        resolution_class_version=RESOLUTION_CLASS_VERSION,
        target_geometry=Geometry(
            width=resolution_class.width,
            height=resolution_class.height,
        ),
    )


def _canonical_effect(effect: ProfileEffect) -> ProfileEffect:
    """Validate one effect and store its canonical parameter dictionary."""
    definition = EFFECT_REGISTRY.get(effect.name)
    if definition is None:
        raise EngineError("unknown_effect", f"unknown effect: {effect.name}", "validate")
    try:
        params = definition.params_model.model_validate(effect.params)
    except ValidationError as exc:
        raise EngineError(
            "invalid_job",
            f"effect {effect.name}: {format_validation_error(exc)}",
            "validate",
        ) from exc
    return ProfileEffect(name=effect.name, params=params.model_dump(mode="json"))


_UNIQ_SEGMENT_SPEED_V1_EFFECTS: tuple[ProfileEffect, ...] = (
    ProfileEffect(
        name="segment_speed",
        params={
            "intensity_min": 0.04,
            "intensity_max": 0.08,
            "factor_min": 0.96,
            "factor_max": 1.04,
            "distribution": "uniform",
        },
    ),
)

_UNIQ_OVERLAY_V1_EFFECTS: tuple[ProfileEffect, ...] = (
    ProfileEffect(
        name="overlay",
        params={
            "overlay_probability_min": 1.0,
            "overlay_probability_max": 1.0,
            "overlay_opacity_min": 0.15,
            "overlay_opacity_max": 0.35,
            "overlay_scale_min": 0.8,
            "overlay_scale_max": 1.2,
            "overlay_position": "full",
            "overlay_chromakey_enabled": True,
            "overlay_chromakey_color": "0x000000",
            "overlay_chromakey_similarity": 0.05,
            "overlay_require_asset": True,
        },
    ),
)

PRODUCTION_PROFILES: tuple[Profile, ...] = (
    build_profile(
        UNIQ_SEGMENT_SPEED_V1_ID,
        _UNIQ_SEGMENT_SPEED_V1_EFFECTS,
        with_resolution_class=True,
    ),
    build_profile(
        UNIQ_OVERLAY_V1_ID,
        _UNIQ_OVERLAY_V1_EFFECTS,
        with_resolution_class=True,
    ),
)


def register_profile(profile: Profile) -> None:
    """Register one profile explicitly, refusing a conflicting replacement."""
    existing = PROFILE_REGISTRY.get(profile.id)
    if existing is not None and existing != profile:
        raise EngineError("invalid_job", f"profile already registered: {profile.id}", "validate")
    PROFILE_REGISTRY[profile.id] = profile


def register_production_profiles() -> None:
    """Register every production profile; a repeated call is an idempotent no-op."""
    for profile in PRODUCTION_PROFILES:
        register_profile(profile)


def profiles_manifest() -> dict[str, list[dict[str, str]]]:
    """Return the id-sorted manifest of the production profiles only."""
    return {
        "profiles": [
            {"id": profile.id, "recipe_version": profile.recipe_version}
            for profile in sorted(PRODUCTION_PROFILES, key=lambda item: item.id)
        ]
    }


def resolve_profile(profile_id: str) -> Profile:
    """Resolve an explicit profile or generate one for a valid external id.

    Explicit production profiles and registered profiles take priority. The
    ``channel/`` namespace assembles a deterministic channel profile from fixed
    slots. The reserved ``legacy/`` and ``uniq/`` namespaces require explicit
    registration; other valid external ids come from the approved profile
    families.
    """
    profile = PROFILE_REGISTRY.get(profile_id)
    if profile is not None:
        return profile
    for production in PRODUCTION_PROFILES:
        if production.id == profile_id:
            return production
    validate_external_profile_id(profile_id)
    if profile_id.startswith("channel/"):
        return assemble_channel_profile(profile_id[len("channel/") :])
    if is_reserved_profile_id(profile_id):
        raise EngineError("unknown_profile", f"unknown profile: {profile_id}", "validate")
    return generate_profile(profile_id)


def profile_from_job(job: Job) -> Profile:
    """Build the internal legacy profile for a version 1 job document.

    The legacy job contract keeps the source frame; only resolved profiles and
    channels receive a resolution class.
    """
    effect = job.recipe.effects[0]
    entry = ProfileEffect(name=effect.name, params=effect.params.model_dump(mode="json"))
    return build_profile(LEGACY_PROFILE_ID, (entry,))


def profile_normalizes_geometry(profile: Profile) -> bool:
    """Return whether the profile guarantees an even, class-sized output frame."""
    if profile.target_geometry is not None:
        return True
    return any(
        definition is not None and definition.normalizes_geometry
        for definition in (EFFECT_REGISTRY.get(effect.name) for effect in profile.effects)
    )


def prepare_overlay_manifest(
    profile: Profile,
    manifest: Path | None,
) -> OverlayAssetPool | None:
    """Validate the manifest against the resolved profile before rendering."""
    if manifest is None:
        return None
    if not any(effect.name == "overlay" for effect in profile.effects):
        raise EngineError(
            "invalid_job",
            f"profile {profile.id} has no overlay effect for overlay manifest",
            "validate",
        )
    return load_overlay_manifest(manifest)


def build_stage_context(
    source: MediaInfo,
    duration: float,
    seed: int,
    strip_fps: bool,
    has_audio: bool,
    geometry: Geometry | None,
    canonical: bool,
    frames: int | None,
    fps: float | None,
    audio_duration: float | None,
    constant_frame_rate: bool,
    profile_id: str | None = None,
    overlay_pool: OverlayAssetPool | None = None,
) -> EffectContext:
    """Build the planning context of one stage from the previous geometry."""
    return EffectContext(
        profile_id=profile_id,
        overlay_pool=overlay_pool,
        source=source,
        input_duration=duration,
        seed=seed,
        strip_fps=strip_fps,
        has_audio=has_audio,
        geometry=geometry,
        canonical=canonical,
        input_frames=frames,
        input_fps=fps,
        input_audio_duration=audio_duration,
        constant_frame_rate=constant_frame_rate,
    )
