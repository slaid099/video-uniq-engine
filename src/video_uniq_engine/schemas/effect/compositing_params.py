"""Typed parameter models for the compositing effect wave.

Defaults and bounds follow the donor ``video_uniq.config`` working ranges:
overlay transforms, ghost self-composite layers and picture-in-picture
composition. Every model rejects inverted ranges, empty asset pools, unsafe
asset directories and colors outside the FFmpeg ``0xRRGGBB`` form.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Literal

from pydantic import Field, field_validator

from video_uniq_engine.schemas.effect.range import RangeModel

__all__ = [
    "BlendMode",
    "GhostCompositeParams",
    "GhostMode",
    "OverlayParams",
    "OverlayPosition",
    "PipCompositeParams",
    "PipMode",
    "PipPosition",
    "SplitOrientation",
]

BlendMode = Literal["normal", "overlay", "multiply", "screen", "addition"]
OverlayPosition = Literal["full", "center", "top", "bottom", "random_offset"]
GhostMode = Literal["blurred_clone", "shifted_clone", "solid_color"]
PipMode = Literal["pip", "split_screen", "self_blur"]
PipPosition = Literal["center", "top_left", "top_right", "bottom_left", "bottom_right"]
SplitOrientation = Literal["horizontal", "vertical"]

_COLOR = re.compile(r"^0x[0-9a-fA-F]{6}$")
_BLEND_MODES: tuple[BlendMode, ...] = ("normal", "overlay", "multiply", "screen", "addition")
_GHOST_MODES: tuple[GhostMode, ...] = ("blurred_clone", "shifted_clone", "solid_color")
_PIP_MODES: tuple[PipMode, ...] = ("pip", "split_screen")
_PIP_POSITIONS: tuple[PipPosition, ...] = (
    "center",
    "top_left",
    "top_right",
    "bottom_left",
    "bottom_right",
)
_SPLIT_ORIENTATIONS: tuple[SplitOrientation, ...] = ("horizontal", "vertical")


def _relative_asset_dir(value: str) -> str:
    """Validate one asset directory relative to an engine asset root."""
    if not value or "\\" in value:
        raise ValueError("asset directory must be a relative POSIX path")
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts:
        raise ValueError("asset directory must be relative to an asset root")
    if any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("asset directory must not contain traversal segments")
    return path.as_posix()


def _require_pool(value: tuple[object, ...], name: str) -> None:
    """Reject an empty deterministic pool before planning consumes the RNG."""
    if not value:
        raise ValueError(f"{name} must not be empty")


class OverlayParams(RangeModel):
    """Parameters of the external-video ``overlay`` effect."""

    overlay_dir: str = Field(default="overlays", min_length=1)
    overlay_probability_min: float = Field(default=1.0, ge=0.0, le=1.0)
    overlay_probability_max: float = Field(default=1.0, ge=0.0, le=1.0)
    overlay_opacity_min: float = Field(default=0.15, ge=0.0, le=1.0)
    overlay_opacity_max: float = Field(default=0.35, ge=0.0, le=1.0)
    overlay_scale_min: float = Field(default=0.8, ge=0.1, le=3.0)
    overlay_scale_max: float = Field(default=1.2, ge=0.1, le=3.0)
    overlay_position: OverlayPosition = "full"
    overlay_hue_shift_enabled: bool = True
    overlay_hue_shift_min: float = Field(default=-30.0, ge=-180.0, le=180.0)
    overlay_hue_shift_max: float = Field(default=30.0, ge=-180.0, le=180.0)
    overlay_blend_mode_enabled: bool = True
    overlay_blend_mode_pool: tuple[BlendMode, ...] = _BLEND_MODES
    overlay_flip_horizontal_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    overlay_flip_horizontal_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    overlay_flip_vertical_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    overlay_flip_vertical_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    overlay_speed_min: float = Field(default=0.3, ge=0.1, le=5.0)
    overlay_speed_max: float = Field(default=3.0, ge=0.1, le=5.0)
    overlay_rotation_pool: tuple[Literal[0, 90, 180, 270], ...] = (0, 90, 180, 270)
    overlay_reverse_enabled: bool = True
    overlay_reverse_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    overlay_reverse_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    overlay_loop_enabled: bool = True
    overlay_ping_pong: bool = True
    overlay_chromakey_enabled: bool = True
    overlay_chromakey_color: str = Field(default="0x000000", pattern=r"^0x[0-9a-fA-F]{6}$")
    overlay_chromakey_similarity: float = Field(default=0.05, ge=0.0, le=1.0)
    overlay_require_asset: bool = False

    @field_validator("overlay_dir")
    @classmethod
    def _validate_dir(cls, value: str) -> str:
        return _relative_asset_dir(value)

    @field_validator("overlay_blend_mode_pool")
    @classmethod
    def _validate_blend_modes(cls, value: tuple[BlendMode, ...]) -> tuple[BlendMode, ...]:
        _require_pool(value, "overlay_blend_mode_pool")
        return value

    @field_validator("overlay_rotation_pool")
    @classmethod
    def _validate_rotations(
        cls,
        value: tuple[Literal[0, 90, 180, 270], ...],
    ) -> tuple[Literal[0, 90, 180, 270], ...]:
        _require_pool(value, "overlay_rotation_pool")
        return value


class GhostCompositeParams(RangeModel):
    """Parameters of the source-derived ``ghost_composite`` effect."""

    ghost_composite_mode: GhostMode | None = None
    ghost_composite_mode_pool: tuple[GhostMode, ...] = _GHOST_MODES
    ghost_composite_skip_min: float = Field(default=0.25, ge=0.0, le=1.0)
    ghost_composite_skip_max: float = Field(default=0.25, ge=0.0, le=1.0)
    ghost_composite_opacity_min: float = Field(default=0.88, ge=0.0, le=1.0)
    ghost_composite_opacity_max: float = Field(default=0.97, ge=0.0, le=1.0)
    ghost_composite_blur_sigma_min: float = Field(default=40.0, ge=0.0, le=500.0)
    ghost_composite_blur_sigma_max: float = Field(default=100.0, ge=0.0, le=500.0)
    ghost_composite_shift_x_min: float = Field(default=-10.0, ge=-500.0, le=500.0)
    ghost_composite_shift_x_max: float = Field(default=10.0, ge=-500.0, le=500.0)
    ghost_composite_shift_y_min: float = Field(default=-10.0, ge=-500.0, le=500.0)
    ghost_composite_shift_y_max: float = Field(default=10.0, ge=-500.0, le=500.0)
    ghost_composite_shift_scale_min: float = Field(default=1.0, ge=1.0, le=3.0)
    ghost_composite_shift_scale_max: float = Field(default=1.03, ge=1.0, le=3.0)
    ghost_composite_solid_color_pool: tuple[str, ...] = (
        "0x101010",
        "0x1a1a1a",
        "0x202020",
        "0x2a2a2a",
    )

    @field_validator("ghost_composite_mode_pool")
    @classmethod
    def _validate_modes(cls, value: tuple[GhostMode, ...]) -> tuple[GhostMode, ...]:
        _require_pool(value, "ghost_composite_mode_pool")
        return value

    @field_validator("ghost_composite_solid_color_pool")
    @classmethod
    def _validate_colors(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        _require_pool(value, "ghost_composite_solid_color_pool")
        if any(_COLOR.fullmatch(color) is None for color in value):
            raise ValueError("solid colors must use the 0xRRGGBB form")
        return value


class PipCompositeParams(RangeModel):
    """Parameters of ``pip_composite`` over an external video or the same clip.

    The external ``pip`` and ``split_screen`` modes keep their asset contract.
    The ``self_blur`` mode uses only the ``pip_self_blur_*`` ranges: a blurred
    cover background made from the same clip and a scaled sharp foreground.
    """

    pip_dir: str = Field(default="backgrounds", min_length=1)
    pip_skip_min: float = Field(default=0.25, ge=0.0, le=1.0)
    pip_skip_max: float = Field(default=0.25, ge=0.0, le=1.0)
    pip_scale_min: float = Field(default=0.7, ge=0.1, le=1.0)
    pip_scale_max: float = Field(default=0.9, ge=0.1, le=1.0)
    pip_composite_mode: PipMode | None = None
    pip_mode_pool: tuple[PipMode, ...] = _PIP_MODES
    pip_composite_position: PipPosition | None = None
    pip_position_pool: tuple[PipPosition, ...] = _PIP_POSITIONS
    pip_composite_split_orientation: SplitOrientation | None = None
    pip_split_orientation_pool: tuple[SplitOrientation, ...] = _SPLIT_ORIENTATIONS
    pip_require_asset: bool = False
    pip_self_blur_zoom_min: float = Field(default=1.10, ge=1.0, le=3.0)
    pip_self_blur_zoom_max: float = Field(default=1.30, ge=1.0, le=3.0)
    pip_self_blur_blur_sigma_min: float = Field(default=30.0, ge=0.0, le=500.0)
    pip_self_blur_blur_sigma_max: float = Field(default=50.0, ge=0.0, le=500.0)
    pip_self_blur_scale_min: float = Field(default=0.85, ge=0.85, le=1.0)
    pip_self_blur_scale_max: float = Field(default=0.85, ge=0.85, le=1.0)

    @field_validator("pip_dir")
    @classmethod
    def _validate_dir(cls, value: str) -> str:
        return _relative_asset_dir(value)

    @field_validator("pip_mode_pool")
    @classmethod
    def _validate_modes(cls, value: tuple[PipMode, ...]) -> tuple[PipMode, ...]:
        _require_pool(value, "pip_mode_pool")
        return value

    @field_validator("pip_position_pool")
    @classmethod
    def _validate_positions(cls, value: tuple[PipPosition, ...]) -> tuple[PipPosition, ...]:
        _require_pool(value, "pip_position_pool")
        return value

    @field_validator("pip_split_orientation_pool")
    @classmethod
    def _validate_orientations(
        cls,
        value: tuple[SplitOrientation, ...],
    ) -> tuple[SplitOrientation, ...]:
        _require_pool(value, "pip_split_orientation_pool")
        return value
