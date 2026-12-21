"""Strict external overlay manifest contract."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

__all__ = ["OverlayManifest", "OverlayManifestEntry"]

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class OverlayManifestEntry(BaseModel):
    """One external overlay asset referenced by relative POSIX path."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        if not _SHA256.fullmatch(value):
            raise ValueError("sha256 must be 64 lowercase hex characters")
        return value

    @field_validator("path")
    @classmethod
    def _validate_path(cls, value: str) -> str:
        if (
            value.startswith("/")
            or "\\" in value
            or value.endswith("/")
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
            or any(part in {"", ".", ".."} for part in value.split("/"))
        ):
            raise ValueError("path must be a canonical relative POSIX path")
        return value


class OverlayManifest(BaseModel):
    """Versioned external overlay manifest."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    overlays: tuple[OverlayManifestEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_unique(self) -> OverlayManifest:
        ids = [entry.id for entry in self.overlays]
        if len(ids) != len(set(ids)):
            raise ValueError("overlay ids must be unique")
        paths = [entry.path for entry in self.overlays]
        if len(paths) != len(set(paths)):
            raise ValueError("overlay paths must be unique")
        return self
