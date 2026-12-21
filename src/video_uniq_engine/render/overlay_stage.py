"""Manifest validation and passport overlay report assembly."""

from __future__ import annotations

from pathlib import Path

from video_uniq_engine.effects.overlay_manifest import load_overlay_manifest
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.schemas.media.assets import OverlayAssetPool
from video_uniq_engine.schemas.result.models import AppliedEffect, OverlayReport

__all__ = ["overlay_report", "prepare_overlay_manifest"]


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


def overlay_report(effects: tuple[AppliedEffect, ...]) -> OverlayReport | None:
    """Record the manifest overlay outcome, including deterministic skips."""
    for effect in effects:
        if effect.name != "overlay":
            continue
        params = effect.params or {}
        if params.get("manifest_sha256") is None:
            return None
        decision = params.get("decision", "apply" if effect.applied else "skip")
        reason = effect.reason or params.get("reason") or params.get("skip_reason")
        return OverlayReport(
            manifest_sha256=str(params["manifest_sha256"]),
            decision="apply" if decision == "apply" else "skip",
            reason=None if decision == "apply" else str(reason or "skipped"),
            asset_id=params.get("asset_id"),
            asset_sha256=params.get("asset_sha256"),
            params=params,
        )
    return None
