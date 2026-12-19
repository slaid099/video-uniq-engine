"""Schemas for the real-video calibration corpus and sweep cases."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Annotated, Any, Literal, Self

from pydantic import Field, field_validator, model_validator

from video_uniq_engine.schemas.common.models import StrictModel

__all__ = [
    "CalibrationCase",
    "CalibrationCases",
    "CaseEffect",
    "CorpusEntry",
    "CorpusManifest",
]

_SHA256_PATTERN = r"^[0-9a-f]{64}$"


def _non_blank(value: str) -> str:
    """Reject an identifier that carries only whitespace."""
    if not value.strip():
        raise ValueError("value must not be blank")
    return value


class CorpusEntry(StrictModel):
    """One real video of the persistent calibration corpus."""

    id: str = Field(min_length=1)
    path: str = Field(min_length=1)
    category: Literal["voice", "music"]
    has_text: bool
    duration_s: float = Field(gt=0.0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps: float = Field(gt=0.0)
    audio: bool
    bytes: int = Field(ge=0)
    sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        return _non_blank(value)

    @field_validator("path")
    @classmethod
    def _validate_path(cls, value: str) -> str:
        """Require a relative POSIX path that cannot escape the corpus root."""
        if "\\" in value:
            raise ValueError("path must use POSIX separators")
        parsed = PurePosixPath(value)
        if parsed.is_absolute() or ".." in parsed.parts or parsed.as_posix() in {"", "."}:
            raise ValueError("path must be relative to the corpus root")
        return parsed.as_posix()


class CorpusManifest(StrictModel):
    """Versioned list of every file expected in the calibration corpus."""

    schema_version: Literal[1]
    entries: tuple[CorpusEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_uniqueness(self) -> Self:
        ids = [entry.id for entry in self.entries]
        paths = [entry.path for entry in self.entries]
        if len(set(ids)) != len(ids):
            raise ValueError("corpus manifest duplicates an entry id")
        if len(set(paths)) != len(paths):
            raise ValueError("corpus manifest duplicates an entry path")
        return self


class CaseEffect(StrictModel):
    """One effect entry of a calibration case, validated later by the registry."""

    name: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _non_blank(value)


class CalibrationCase(StrictModel):
    """A named effect recipe swept across the corpus for listed attempts."""

    id: str = Field(min_length=1)
    effects: tuple[CaseEffect, ...] = Field(min_length=1)
    attempts: tuple[Annotated[int, Field(strict=True, ge=0)], ...] = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        return _non_blank(value)


class CalibrationCases(StrictModel):
    """Versionless top-level case document accepted by the sweep command."""

    cases: tuple[CalibrationCase, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_ids(self) -> Self:
        ids = [case.id for case in self.cases]
        if len(set(ids)) != len(ids):
            raise ValueError("cases document duplicates an id")
        return self
