"""Bounded asset roots and deterministic compositing asset selection.

Asset files never come from an absolute path in a render request. A profile
names a directory relative to one of the roots listed in
``VIDEO_UNIQ_ENGINE_ASSET_ROOTS``; the engine resolves the real file, rejects
symlink escapes and returns the selected path with its digest and media facts.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from random import Random

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.media.assets import (
    AssetChoice,
    AssetRecord,
    AudioAssetChoice,
    AudioAssetRecord,
)
from video_uniq_engine.utils.ffmpeg import probe_audio, probe_media

__all__ = [
    "ASSET_ROOTS_ENV",
    "AUDIO_EXTENSIONS",
    "OVERLAY_EXTENSIONS",
    "VIDEO_EXTENSIONS",
    "AssetChoice",
    "AssetRecord",
    "AudioAssetChoice",
    "AudioAssetRecord",
    "asset_roots",
    "background_choice",
    "choose_asset",
    "choose_audio_asset",
]

ASSET_ROOTS_ENV = "VIDEO_UNIQ_ENGINE_ASSET_ROOTS"
OVERLAY_EXTENSIONS = frozenset({".mp4", ".avi", ".mov", ".mkv", ".flv", ".wmv", ".webm"})
VIDEO_EXTENSIONS = OVERLAY_EXTENSIONS
AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"})
_BG_PREFIX = "bg_"
_BG_VIDEO = "bg_video.mp4"


def asset_roots() -> tuple[Path, ...]:
    """Return the configured asset roots, in precedence order.

    The roots come only from ``VIDEO_UNIQ_ENGINE_ASSET_ROOTS`` (an
    ``os.pathsep`` separated list). An unset or empty list means compositing
    assets are unavailable, which every caller records as an explicit skip.
    """
    raw = os.environ.get(ASSET_ROOTS_ENV, "")
    roots: list[Path] = []
    for entry in raw.split(os.pathsep):
        if entry.strip():
            roots.append(Path(entry).expanduser().resolve())
    return tuple(roots)


def choose_asset(
    relative_dir: str,
    *,
    rng: Random,
    extensions: Iterable[str] = OVERLAY_EXTENSIONS,
    preferred: str | None = None,
    prefix: str | None = None,
    randomize: bool = True,
) -> AssetChoice:
    """Select and probe one asset from a sorted, root-bounded pool.

    The first configured root that contains ``relative_dir`` wins. Files are
    filtered by extension (and an optional name prefix), sorted by name, and
    chosen with the supplied effect RNG, so filesystem iteration order never
    changes the selection. ``preferred`` names a canonical file that wins
    without consuming the RNG, matching the donor ``bg_video.mp4`` priority.
    ``randomize=False`` selects the first sorted candidate instead.

    Raises:
        EngineError: With ``asset_invalid`` when the configured directory or a
            candidate escapes its root through ``..`` or a symlink.
    """
    roots = asset_roots()
    if not roots:
        return AssetChoice(None, "asset_root_unavailable")
    resolved_dir, root = _resolve_directory(relative_dir, roots)
    if resolved_dir is None or root is None:
        return AssetChoice(None, "asset_missing")
    candidates = _candidates(resolved_dir, root, set(extensions), prefix)
    if not candidates:
        return AssetChoice(None, "asset_missing")
    path, asset_id = _pick(candidates, rng, preferred, randomize)
    record = _load(path, asset_id)
    if record is None:
        return AssetChoice(None, "asset_invalid")
    return AssetChoice(record, None)


def choose_audio_asset(
    relative_dir: str,
    *,
    rng: Random,
) -> AudioAssetChoice:
    """Select and probe one audio asset from a sorted, root-bounded pool.

    Selection is the donor ``random.Random(seed).choice(sorted(files))``: the
    first configured root that contains ``relative_dir`` wins, candidates are
    filtered by the supported audio extensions and sorted by name, so
    filesystem iteration order can never change which file is picked.

    Raises:
        EngineError: With ``asset_invalid`` when the configured directory or a
            candidate escapes its root through ``..`` or a symlink.
    """
    roots = asset_roots()
    if not roots:
        return AudioAssetChoice(None, "asset_root_unavailable")
    resolved_dir, root = _resolve_directory(relative_dir, roots)
    if resolved_dir is None or root is None:
        return AudioAssetChoice(None, "asset_missing")
    candidates = _candidates(resolved_dir, root, set(AUDIO_EXTENSIONS), None)
    if not candidates:
        return AudioAssetChoice(None, "asset_missing")
    path, asset_id = _pick(candidates, rng, None, True)
    record = _load_audio(path, asset_id)
    if record is None:
        return AudioAssetChoice(None, "asset_invalid")
    return AudioAssetChoice(record, None)


def _load_audio(path: Path, asset_id: str) -> AudioAssetRecord | None:
    """Hash and probe one selected audio asset, returning ``None`` when broken."""
    try:
        digest = _sha256(path)
        info = probe_audio(path)
    except (EngineError, OSError):
        return None
    if info.sample_rate is None or info.channels is None:
        return None
    return AudioAssetRecord(path=path, asset_id=asset_id, sha256=digest, info=info)


def _resolve_directory(
    relative_dir: str,
    roots: tuple[Path, ...],
) -> tuple[Path | None, Path | None]:
    """Resolve a safe relative directory inside the first matching root."""
    logical = PurePosixPath(relative_dir)
    if logical.is_absolute() or any(part in {"", ".", ".."} for part in logical.parts):
        raise EngineError("asset_invalid", f"asset directory escapes the root: {relative_dir}")
    for root in roots:
        candidate = root.joinpath(*logical.parts)
        try:
            resolved = candidate.resolve()
        except OSError as exc:
            raise EngineError("asset_invalid", f"cannot resolve asset directory: {exc}") from exc
        if not resolved.is_relative_to(root):
            raise EngineError("asset_invalid", f"asset directory escapes the root: {relative_dir}")
        if resolved.is_dir():
            return resolved, root
    return None, None


def _candidates(
    directory: Path,
    root: Path,
    extensions: set[str],
    prefix: str | None,
) -> list[tuple[Path, str]]:
    """Collect safe files in sorted name order with root-relative ids."""
    found: list[tuple[Path, str]] = []
    for entry in directory.iterdir():
        if not entry.is_file() or entry.suffix.lower() not in extensions:
            continue
        if prefix is not None and not entry.name.startswith(prefix):
            continue
        resolved = entry.resolve()
        if not resolved.is_relative_to(root):
            raise EngineError("asset_invalid", f"asset symlink escapes the root: {entry.name}")
        found.append((resolved, resolved.relative_to(root).as_posix()))
    return sorted(found, key=lambda item: item[0].name)


def _pick(
    candidates: list[tuple[Path, str]],
    rng: Random,
    preferred: str | None,
    randomize: bool,
) -> tuple[Path, str]:
    """Pick the canonical preferred name, one seeded candidate or the first."""
    if preferred is not None:
        for path, asset_id in candidates:
            if path.name == preferred:
                return path, asset_id
    if randomize:
        return rng.choice(candidates)
    return candidates[0]


def _load(path: Path, asset_id: str) -> AssetRecord | None:
    """Hash and probe one selected asset, returning ``None`` when broken."""
    try:
        digest = _sha256(path)
        info = probe_media(path)
    except (EngineError, OSError):
        return None
    return AssetRecord(path=path, asset_id=asset_id, sha256=digest, info=info)


def _sha256(path: Path) -> str:
    """Hash one asset file without loading it into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def background_choice(rng: Random, relative_dir: str) -> AssetChoice:
    """Select a background pool file, preferring ``bg_video.mp4``.

    Only ``bg_*`` videos participate, so unrelated assets in a background
    directory cannot be picked by accident. Without the canonical name the
    first file in sorted order wins, which matches the donor ``find_bg_video``
    and keeps the choice independent of filesystem iteration order.
    """
    return choose_asset(
        relative_dir,
        rng=rng,
        preferred=_BG_VIDEO,
        prefix=_BG_PREFIX,
        randomize=False,
    )
