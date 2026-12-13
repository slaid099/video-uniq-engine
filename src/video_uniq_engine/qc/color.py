"""QC checks for the pixel format, range and matrix output contract."""

from __future__ import annotations

from typing import Literal

from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import OutputColor
from video_uniq_engine.schemas.result.models import QcCheck

__all__ = ["color_contract_checks"]


def color_contract_checks(output: MediaInfo, expected: OutputColor) -> list[QcCheck]:
    """Check the pixel format, range and matrix promised by a color profile."""
    pixel_format = (output.pix_fmt or "").lower()
    color_range = _normalize_color_range(output.color_range)
    colorspace = (output.colorspace or "").lower()
    return [
        QcCheck(
            name="pixel_format",
            status=_status(pixel_format == expected.pixel_format.lower()),
            details=f"expected {expected.pixel_format}, output {output.pix_fmt}",
        ),
        QcCheck(
            name="color_range",
            status=_status(color_range == expected.color_range),
            details=f"expected {expected.color_range}, output {output.color_range}",
        ),
        QcCheck(
            name="colorspace",
            status=_status(colorspace == expected.colorspace.lower()),
            details=f"expected {expected.colorspace}, output {output.colorspace}",
        ),
    ]


def _normalize_color_range(value: str | None) -> str:
    """Map FFprobe ``limited``/``full`` aliases to ``tv``/``pc``."""
    text = (value or "").strip().lower()
    if text in {"pc", "full", "2"}:
        return "pc"
    return "tv"


def _status(ok: bool) -> Literal["pass", "fail"]:
    """Map a boolean contract check to its QC status."""
    return "pass" if ok else "fail"
