"""Loading and fail-closed validation of external overlay manifests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath

from pydantic import ValidationError

from video_uniq_engine.effects.config import (
    OVERLAY_EXTENSIONS,
    AssetRecord,
    _load,
    asset_roots,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.common.validation import format_validation_error
from video_uniq_engine.schemas.media.assets import OverlayAssetPool
from video_uniq_engine.schemas.media.overlay_manifest import (
    OverlayManifest,
    OverlayManifestEntry,
)

__all__ = ["load_overlay_manifest"]


def _read_manifest(path: Path) -> tuple[bytes, OverlayManifest]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise EngineError("asset_invalid", f"overlay manifest is unreadable: {exc}") from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EngineError("asset_invalid", f"overlay manifest is not valid JSON: {exc}") from exc
    try:
        manifest = OverlayManifest.model_validate(payload)
    except ValidationError as exc:
        detail = format_validation_error(exc)
        raise EngineError("asset_invalid", f"overlay manifest is invalid: {detail}") from exc
    return raw, manifest


def _validate_overlay_path(relative: str) -> PurePosixPath:
    if (
        not relative
        or relative.startswith("/")
        or "\\" in relative
        or relative.endswith("/")
        or any(ord(char) < 32 or ord(char) == 127 for char in relative)
        or any(part in {"", ".", ".."} for part in relative.split("/"))
    ):
        raise EngineError("asset_invalid", f"overlay path escapes the root: {relative}")
    logical = PurePosixPath(relative)
    if logical.suffix.lower() not in OVERLAY_EXTENSIONS:
        raise EngineError("asset_invalid", f"unsupported overlay extension: {relative}")
    return logical


def _find_overlay_file(roots: tuple[Path, ...], logical: PurePosixPath, relative: str) -> Path:
    for root in roots:
        candidate = root.joinpath(*logical.parts)
        try:
            target = candidate.resolve()
        except (OSError, RuntimeError, ValueError) as exc:
            raise EngineError(
                "asset_invalid",
                f"overlay path cannot be resolved: {relative}",
            ) from exc
        if not target.is_relative_to(root):
            raise EngineError("asset_invalid", f"overlay symlink escapes the root: {relative}")
        if target.exists():
            return target
    raise EngineError("asset_missing", f"overlay asset is missing: {relative}")


def _load_overlay_entry(roots: tuple[Path, ...], entry: OverlayManifestEntry) -> AssetRecord:
    logical = _validate_overlay_path(entry.path)
    resolved = _find_overlay_file(roots, logical, entry.path)
    if not resolved.is_file():
        raise EngineError("asset_invalid", f"overlay asset is not a regular file: {entry.path}")
    record = _load(resolved, entry.id)
    if record is None:
        raise EngineError("asset_invalid", f"overlay asset cannot be probed: {entry.path}")
    if record.sha256 != entry.sha256:
        raise EngineError("asset_invalid", f"overlay sha256 mismatch: {entry.path}")
    return record


def load_overlay_manifest(path: Path) -> OverlayAssetPool:
    """Load and validate an external overlay manifest before rendering."""
    raw, manifest = _read_manifest(path)
    roots = asset_roots()
    if not roots:
        raise EngineError("asset_missing", "overlay manifest requires asset roots")
    records = [_load_overlay_entry(roots, entry) for entry in manifest.overlays]
    records.sort(key=lambda item: item.asset_id)
    return OverlayAssetPool(
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
        assets=tuple(records),
    )
