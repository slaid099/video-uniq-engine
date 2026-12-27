"""FFmpeg geometry helpers shared by the geometry effect wave."""

from __future__ import annotations

import math

__all__ = [
    "MIN_CROP_DIM",
    "ceil_even",
    "clamp_blur_radius",
    "clamp_crop_expr",
    "even_dimension",
    "even_size",
    "rotation_cover_scale",
]

_MIN_CROP_DIM = 2
MIN_CROP_DIM = _MIN_CROP_DIM


def clamp_crop_expr(target_dim: int, *, shrink: int = 0, axis: str = "w") -> str:
    """Return an FFmpeg crop expression bounded by the runtime frame size.

    A crop target is usually a planning-time constant, while the frame can be
    smaller after a preceding effect. The expression clamps the target to the
    current ``iw``/``ih`` and keeps the FFmpeg minimum of two pixels.

    Args:
        target_dim: Desired crop width or height from the plan.
        shrink: Pixels removed from the target and from the runtime frame,
            used by effects that need a moving crop margin.
        axis: ``"w"`` to clamp against ``iw``, ``"h"`` against ``ih``.

    Returns:
        An expression such as ``max(2,min(iw,320))``.
    """
    runtime = "ih" if axis == "h" else "iw"
    inner = target_dim - shrink
    if shrink > 0:
        return f"max({_MIN_CROP_DIM},min({runtime}-{shrink},{inner}))"
    return f"max({_MIN_CROP_DIM},min({runtime},{target_dim}))"


def clamp_blur_radius(width: int, height: int, radius: float) -> float:
    """Clamp one blur radius or sigma to the smaller frame side.

    ``(min(width, height) - 1) // 2`` is the largest radius that still reads
    real pixels inside the frame. A non-positive frame dimension and a
    negative or non-finite radius clamp to zero, so FFmpeg never rejects a
    tiny frame or an oversized planned blur.
    """
    if width <= 0 or height <= 0:
        return 0.0
    limit = max(0, (min(width, height) - 1) // 2)
    if not math.isfinite(radius) or radius < 0.0:
        return 0.0
    return min(float(radius), float(limit))


def even_dimension(value: int) -> int:
    """Return the largest even dimension not exceeding ``value``, minimum two."""
    if value <= _MIN_CROP_DIM:
        return _MIN_CROP_DIM
    return value - value % 2


def ceil_even(value: int) -> int:
    """Return the smallest even dimension not below ``value``, minimum two."""
    if value <= _MIN_CROP_DIM:
        return _MIN_CROP_DIM
    return value + value % 2


def even_size(width: int, height: int) -> tuple[int, int]:
    """Normalize a planned frame size to even positive dimensions."""
    return even_dimension(width), even_dimension(height)


def rotation_cover_scale(width: int, height: int, angle_degrees: float) -> float:
    """Return the minimal scale that hides empty corners after a rotation.

    Scaling the frame by this factor before rotating gives a rotated rectangle
    large enough to contain the original frame at its centre, so the following
    centre crop contains source pixels only.
    """
    if width <= 0 or height <= 0:
        raise ValueError("rotation requires positive dimensions")
    radians = math.radians(angle_degrees)
    if radians == 0.0:
        return 1.0
    ratio = max(width, height) / min(width, height)
    return abs(math.cos(radians)) + abs(math.sin(radians)) * ratio
