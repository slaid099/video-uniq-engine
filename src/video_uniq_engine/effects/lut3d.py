"""Deterministic 3D LUT selection, validation and FFmpeg graph fragments."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.utils.ffmpeg import (
    CANONICAL_COLOR_RANGE,
    CANONICAL_COLORSPACE,
    CANONICAL_PIX_FMT,
)

__all__ = [
    "LUT_EXTENSION",
    "LUT_SIZE",
    "canonical_scale_filter",
    "cube_filter",
    "discover_lut_pool",
    "lut_display_name",
    "lut_root",
    "normalize_matrix",
    "normalize_range",
    "parse_cube",
    "resolve_lut_file",
]

LUT_SIZE = 8
LUT_EXTENSION = ".cube"
_LUT_DATA_ROWS = LUT_SIZE**3
LUT_ROOT = Path(__file__).resolve().parent.parent / "assets" / "luts"

_RANGE_ALIASES = {"pc": "pc", "full": "pc", "2": "pc"}
_MATRIX_ALIASES = {
    "1": "bt709",
    "6": "smpte170m",
    "bt709": "bt709",
    "smpte170m": "smpte170m",
    # PAL sources are reported as bt470bg, but older scale builds only know
    # the equivalent SMPTE 170M name; both select the same coefficients.
    "bt470bg": "smpte170m",
    "fcc": "fcc",
    "smpte240m": "smpte240m",
    # The scale filter has one BT.2020 matrix; both FFprobe spellings are
    # normalized to it because scale does not accept a constant-luminance name.
    "bt2020nc": "bt2020",
    "bt2020c": "bt2020",
    "bt2020": "bt2020",
}


@dataclass(frozen=True)
class _Cube:
    """One validated ``.cube`` asset with its title and grid entries."""

    path: Path
    title: str
    entries: tuple[tuple[float, float, float], ...]


def lut_root() -> Path:
    """Return the engine-owned LUT root directory."""
    return LUT_ROOT


def discover_lut_pool(root: Path | None = None) -> tuple[Path, ...]:
    """Return the sorted pool of ``.cube`` files, empty when none exist."""
    pool_dir = LUT_ROOT if root is None else root
    if not pool_dir.is_dir():
        return ()
    return tuple(sorted(path for path in pool_dir.glob(f"*{LUT_EXTENSION}") if path.is_file()))


def resolve_lut_file(relative: str, root: Path | None = None) -> Path | None:
    """Resolve one profile LUT inside the pool or fail on traversal.

    Returns ``None`` when the reference is safe but the asset is absent. An
    absolute path, a ``..`` segment or a symlink escaping the root is a
    permanent ``asset_invalid`` error, never a silent skip.
    """
    pool_dir = (LUT_ROOT if root is None else root).resolve()
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise EngineError("asset_invalid", f"lut3d path escapes the pool: {relative}")
    resolved = (pool_dir / candidate).resolve()
    if not resolved.is_relative_to(pool_dir):
        raise EngineError("asset_invalid", f"lut3d path escapes the pool: {relative}")
    return resolved if resolved.is_file() else None


def lut_display_name(path: Path, root: Path | None = None) -> str:
    """Return a pool-relative LUT name for the manifest."""
    pool_dir = (LUT_ROOT if root is None else root).resolve()
    try:
        return path.resolve().relative_to(pool_dir).as_posix()
    except ValueError:
        return path.name


def parse_cube(path: Path) -> _Cube:
    """Parse and validate one 8x8x8 ``.cube`` asset.

    The donor pool is 8x8x8 with a ``TITLE`` line and no ``DOMAIN`` lines.
    Anything else is rejected as a permanent ``invalid_asset`` error.
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise EngineError("invalid_asset", f"cannot read LUT {path.name}: {exc}") from exc
    title: str | None = None
    size: int | None = None
    entries: list[tuple[float, float, float]] = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        keyword = line.split(None, 1)[0]
        if keyword == "TITLE":
            raw_title = line.partition("TITLE")[2].strip().strip('"')
            if not raw_title:
                _invalid(path, "empty TITLE")
            title = raw_title
            continue
        if keyword == "LUT_3D_SIZE":
            size = _parse_size(path, line)
            continue
        if keyword.startswith("DOMAIN") or keyword.startswith("LUT_1D"):
            _invalid(path, f"unsupported keyword {keyword}")
        entries.append(_parse_entry(path, line))
    if title is None:
        _invalid(path, "missing TITLE")
    if size != LUT_SIZE:
        _invalid(path, f"LUT_3D_SIZE must be {LUT_SIZE}")
    if len(entries) != _LUT_DATA_ROWS:
        _invalid(path, f"expected {_LUT_DATA_ROWS} data rows, found {len(entries)}")
    return _Cube(path=path, title=title, entries=tuple(entries))


def cube_filter(path: Path) -> str:
    """Return the ``lut3d`` filter for one validated asset."""
    return f"lut3d=file='{_escape_path(path)}'"


def canonical_scale_filter(source: MediaInfo) -> str | None:
    """Return the BT.709/tv normalization prefix needed before color work.

    Every YUV source is pinned to the engine contract explicitly. Untagged
    frames are the important case: FFmpeg 7 and 8 infer different matrix and
    range metadata for them, and that difference leaks into chroma as soon as
    a color filter runs. Naming the input interpretation as BT.709/tv removes
    the inference without resampling a canonical frame. Full-range, non-709
    and 10-bit inputs are converted with the same explicit options.
    """
    pixel_format = (source.pix_fmt or "").lower()
    color_range = normalize_range(source.color_range)
    matrix = normalize_matrix(source.colorspace)
    untagged = source.color_range is None or source.colorspace is None
    needs_conversion = (
        color_range != CANONICAL_COLOR_RANGE
        or matrix != CANONICAL_COLORSPACE
        or (bool(pixel_format) and pixel_format != CANONICAL_PIX_FMT)
        or (pixel_format == CANONICAL_PIX_FMT and untagged)
    )
    if not needs_conversion:
        return None
    if pixel_format and not pixel_format.startswith("yuv"):
        return f"format={CANONICAL_PIX_FMT}"
    return (
        f"scale=in_color_matrix={matrix}:out_color_matrix={CANONICAL_COLORSPACE}:"
        f"in_range={color_range}:out_range={CANONICAL_COLOR_RANGE},"
        f"format={CANONICAL_PIX_FMT}"
    )


def _parse_size(path: Path, line: str) -> int:
    """Parse ``LUT_3D_SIZE`` and keep only a positive integer."""
    parts = line.split()
    if len(parts) != 2 or not parts[1].isdigit():
        _invalid(path, "malformed LUT_3D_SIZE")
    return int(parts[1])


def _parse_entry(path: Path, line: str) -> tuple[float, float, float]:
    """Parse one finite RGB triplet in the 0..1 domain."""
    parts = line.split()
    if len(parts) != 3:
        _invalid(path, f"malformed data row: {line}")
    try:
        red, green, blue = (float(part) for part in parts)
    except ValueError as exc:
        raise EngineError(
            "invalid_asset",
            f"invalid LUT {path.name}: malformed data row",
        ) from exc
    if any(value < 0.0 or value > 1.0 for value in (red, green, blue)):
        _invalid(path, "RGB values must stay within 0..1")
    return red, green, blue


def _invalid(path: Path, reason: str) -> NoReturn:
    """Raise the permanent invalid-asset error for one cube."""
    raise EngineError("invalid_asset", f"invalid LUT {path.name}: {reason}")


def normalize_range(value: str | None) -> str:
    """Map FFprobe range aliases to the FFmpeg ``tv``/``pc`` vocabulary."""
    return _RANGE_ALIASES.get((value or "").strip().lower(), "tv")


def normalize_matrix(value: str | None) -> str:
    """Map FFprobe matrix aliases to a matrix accepted by ``scale``."""
    return _MATRIX_ALIASES.get((value or "").strip().lower(), "bt709")


def _escape_path(path: Path) -> str:
    """Escape a path for a single-quoted FFmpeg filter value."""
    return str(path).replace("\\", "\\\\").replace("'", "\\'")
