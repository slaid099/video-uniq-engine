"""Engine-derived seed for the production render contract."""

from __future__ import annotations

import hashlib

__all__ = ["derive_seed"]


def derive_seed(
    source_sha256: str,
    profile: str,
    recipe_version: str,
    copy_index: int,
    attempt: int,
) -> int:
    """Derive a stable seed from the full production request tuple.

    The same source digest, profile, recipe version, copy index and attempt
    always produce the same seed; another attempt produces another seed.
    """
    material = "\n".join(
        (source_sha256, profile, recipe_version, str(copy_index), str(attempt))
    ).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")
