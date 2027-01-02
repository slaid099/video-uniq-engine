"""Deterministic, versioned resolution classes for profiles and channels.

A profile always renders into exactly one class frame. The class is derived
only from the profile id through a fixed, versioned salted hash, so engine,
effect or build updates never change an existing mapping. The skew is two full
HD buckets of three, matching the product choice that most channels export
1080x1920 while a minority stays at 720x1280.
"""

from __future__ import annotations

import hashlib

from video_uniq_engine.schemas.profile.models import ResolutionClass

__all__ = [
    "FULL_HD_1080x1920",
    "HD_720x1280",
    "RESOLUTION_CLASS_BY_ID",
    "RESOLUTION_CLASSES",
    "RESOLUTION_CLASS_SALT",
    "RESOLUTION_CLASS_VERSION",
    "ResolutionClass",
    "map_profile_resolution_class",
]

RESOLUTION_CLASS_VERSION = "resolution-class-v1"
"""Version of the salted profile-id mapping; a new mapping needs a new version."""

RESOLUTION_CLASS_SALT = "video-uniq-engine/resolution-class/v1:"
"""Fixed salt concatenated with the profile id before hashing."""

_HASH_BUCKETS = 3
_HD_BUCKET = 2


FULL_HD_1080x1920 = ResolutionClass(id="full_hd_1080x1920", width=1080, height=1920)
HD_720x1280 = ResolutionClass(id="hd_720x1280", width=720, height=1280)

RESOLUTION_CLASSES: tuple[ResolutionClass, ...] = (FULL_HD_1080x1920, HD_720x1280)
RESOLUTION_CLASS_BY_ID: dict[str, ResolutionClass] = {
    resolution_class.id: resolution_class for resolution_class in RESOLUTION_CLASSES
}


def map_profile_resolution_class(profile_id: str) -> ResolutionClass:
    """Return the stable resolution class of one profile or channel id.

    The mapping is total over non-empty ids, including ``channel/<id>`` and
    future external ids. It depends only on the fixed, versioned salt and the
    id, never on the source, its size, rotation, fps or the engine version.
    Changing the salt, bucket count or threshold requires a new mapping
    version and approval.

    Raises:
        ValueError: If ``profile_id`` is not a non-empty string.
    """
    if not isinstance(profile_id, str) or not profile_id:
        raise ValueError("profile id must be a non-empty string")
    digest = hashlib.sha256((RESOLUTION_CLASS_SALT + profile_id).encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:8], "big") % _HASH_BUCKETS
    return HD_720x1280 if bucket == _HD_BUCKET else FULL_HD_1080x1920
