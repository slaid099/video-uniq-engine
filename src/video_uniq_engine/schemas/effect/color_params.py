"""Typed parameter models for the color effect wave.

Defaults reproduce the donor working ranges. Field bounds are the donor
configuration limits used as typed validation, so a caller may widen a range
only up to the values FFmpeg and the engine support.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator

from video_uniq_engine.schemas.effect.range import RangeModel

__all__ = [
    "BrightnessParams",
    "ColorbalanceMidtonesParams",
    "ColorbalanceShadowsParams",
    "ContrastParams",
    "CurvesParams",
    "GammaParams",
    "GammaRgbParams",
    "HueSaturationParams",
    "HueShiftParams",
    "Lut3dParams",
    "SaturationParams",
]


class BrightnessParams(RangeModel):
    """Parameters of ``brightness`` in the donor 1.0-neutral space."""

    brightness_min: float = Field(default=0.82, ge=0.0, le=2.0)
    brightness_max: float = Field(default=1.18, ge=0.0, le=2.0)


class ContrastParams(RangeModel):
    """Parameters of ``contrast`` (donor 1.0-neutral multiplier)."""

    contrast_min: float = Field(default=0.82, ge=0.0, le=3.0)
    contrast_max: float = Field(default=1.18, ge=0.0, le=3.0)


class SaturationParams(RangeModel):
    """Parameters of ``saturation`` (donor 1.0-neutral multiplier)."""

    saturation_min: float = Field(default=0.65, ge=0.0, le=3.0)
    saturation_max: float = Field(default=1.35, ge=0.0, le=3.0)


class GammaParams(RangeModel):
    """Parameters of ``gamma`` (donor 1.0-neutral multiplier)."""

    gamma_min: float = Field(default=0.80, ge=0.1, le=3.0)
    gamma_max: float = Field(default=1.20, ge=0.1, le=3.0)


class GammaRgbParams(RangeModel):
    """Parameters of ``gamma_rgb``; R, G and B are drawn independently."""

    gamma_rgb_min: float = Field(default=0.85, ge=0.1, le=3.0)
    gamma_rgb_max: float = Field(default=1.15, ge=0.1, le=3.0)


class HueShiftParams(RangeModel):
    """Parameters of ``hue_shift`` in FFmpeg hue degrees."""

    hue_shift_min: float = Field(default=-15.0, ge=-180.0, le=180.0)
    hue_shift_max: float = Field(default=15.0, ge=-180.0, le=180.0)


class HueSaturationParams(RangeModel):
    """Parameters of ``hue_saturation`` (donor 1.0-neutral multiplier)."""

    hue_saturation_min: float = Field(default=0.8, ge=0.0, le=3.0)
    hue_saturation_max: float = Field(default=1.2, ge=0.0, le=3.0)


class CurvesParams(RangeModel):
    """Parameters of the probabilistic ``curves`` effect."""

    curves_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    curves_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)


class ColorbalanceShadowsParams(RangeModel):
    """Parameters of ``colorbalance_shadows``; the donor jitter is 0.03."""

    colorbalance_shadows_min: float = Field(default=-0.15, ge=-1.0, le=1.0)
    colorbalance_shadows_max: float = Field(default=0.15, ge=-1.0, le=1.0)


class ColorbalanceMidtonesParams(RangeModel):
    """Parameters of ``colorbalance_midtones``; the donor jitter is 0.03."""

    colorbalance_midtones_min: float = Field(default=-0.15, ge=-1.0, le=1.0)
    colorbalance_midtones_max: float = Field(default=0.15, ge=-1.0, le=1.0)


class Lut3dParams(RangeModel):
    """Parameters of ``lut3d``: opacity, channel skip and an optional file."""

    lut3d_opacity_min: float = Field(default=0.15, ge=0.0, le=1.0)
    lut3d_opacity_max: float = Field(default=0.35, ge=0.0, le=1.0)
    lut3d_channel_skip_min: float = Field(default=0.3, ge=0.0, le=1.0)
    lut3d_channel_skip_max: float = Field(default=0.5, ge=0.0, le=1.0)
    lut3d_file: str | None = None

    @field_validator("lut3d_file")
    @classmethod
    def _validate_lut_file(cls, value: str | None) -> str | None:
        """Keep a profile LUT reference inside the engine-owned pool."""
        if value is None:
            return None
        if not value.strip():
            raise ValueError("lut3d_file must not be empty")
        candidate = Path(value)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise ValueError("lut3d_file must stay inside the LUT pool")
        return value
