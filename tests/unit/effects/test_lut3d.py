"""Unit tests for the deterministic 3D LUT pool, parser and color contract."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.effects.lut3d import (
    LUT_SIZE,
    canonical_scale_filter,
    cube_filter,
    discover_lut_pool,
    lut_display_name,
    lut_root,
    parse_cube,
    resolve_lut_file,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.utils.ffmpeg import CANONICAL_PIX_FMT


def _rows(size: int = LUT_SIZE) -> list[str]:
    """Return one valid RGB grid with red changing fastest."""
    denominator = size - 1
    return [
        f"{red / denominator:.6f} {green / denominator:.6f} {blue / denominator:.6f}"
        for blue in range(size)
        for green in range(size)
        for red in range(size)
    ]


def _write_cube(
    path: Path,
    *,
    title: str | None = '"test"',
    size: int | None = LUT_SIZE,
    rows: list[str] | None = None,
    extra: tuple[str, ...] = (),
) -> Path:
    """Write one synthetic cube with optional broken fields."""
    lines: list[str] = []
    if title is not None:
        lines.append(f"TITLE {title}")
    if size is not None:
        lines.append(f"LUT_3D_SIZE {size}")
    lines.extend(extra)
    lines.extend(_rows(size if size and size > 1 else LUT_SIZE) if rows is None else rows)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _source(
    *,
    pix_fmt: str | None = None,
    color_range: str | None = None,
    colorspace: str | None = None,
) -> MediaInfo:
    """Build a probe result with optional color metadata."""
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=2.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=None,
        video_streams=1,
        audio_streams=0,
        other_streams=0,
        pix_fmt=pix_fmt,
        color_range=color_range,
        colorspace=colorspace,
    )


def test_lut_size_matches_the_donor_grid() -> None:
    """The donor pool is 8x8x8, so a cube has exactly 512 data rows."""
    assert LUT_SIZE == 8
    assert LUT_SIZE**3 == 512


def test_packaged_donor_pool_is_complete_and_valid() -> None:
    """Every packaged textual cube parses as an 8-cubed BT.709 asset."""
    pool = discover_lut_pool()

    assert len(pool) == 18
    assert all(path.is_file() and path.suffix == ".cube" for path in pool)
    for path in pool:
        cube = parse_cube(path)
        assert cube.path == path
        assert cube.title
        assert len(cube.entries) == LUT_SIZE**3
        assert all(0.0 <= channel <= 1.0 for entry in cube.entries for channel in entry)


def test_discover_lut_pool_is_sorted_and_ignores_non_cubes(tmp_path: Path) -> None:
    """Pool order is deterministic and unrelated files or directories are skipped."""
    (tmp_path / "z.cube").write_text("x", encoding="utf-8")
    (tmp_path / "a.cube").write_text("x", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    (tmp_path / "fake.cube").mkdir()

    assert [path.name for path in discover_lut_pool(tmp_path)] == ["a.cube", "z.cube"]
    assert discover_lut_pool(tmp_path / "missing") == ()


def test_parse_cube_accepts_the_donor_text_format(tmp_path: Path) -> None:
    """A title, an 8-cubed size and 512 RGB rows are the accepted contract."""
    path = _write_cube(tmp_path / "valid.cube", title='"valid"')

    cube = parse_cube(path)

    assert cube.title == "valid"
    assert cube.entries[0] == (0.0, 0.0, 0.0)
    assert cube.entries[-1] == (1.0, 1.0, 1.0)


@pytest.mark.parametrize(
    "cube",
    [
        {"title": None},
        {"size": 17},
        {"rows": _rows()[:-1]},
        {"rows": [*_rows(), "0.5 0.5 0.5"]},
        {"rows": ["1.2 0.0 0.0", *_rows()[1:]]},
        {"rows": ["-0.1 0.0 0.0", *_rows()[1:]]},
        {"rows": ["0.0 0.0", *_rows()[1:]]},
        {"rows": ["zero 0.0 0.0", *_rows()[1:]]},
        {"title": None, "extra": ("LUT_1D_SIZE 16",)},
        {"extra": ("DOMAIN_MIN 0 0 0",)},
        {"extra": ("DOMAIN_MAX 1 1 1",)},
    ],
)
def test_parse_cube_rejects_malformed_assets(tmp_path: Path, cube: dict[str, object]) -> None:
    """Missing title, wrong grid, out-of-range values and DOMAIN are permanent."""
    path = _write_cube(tmp_path / "broken.cube", **cube)  # type: ignore[arg-type]

    with pytest.raises(EngineError) as excinfo:
        parse_cube(path)

    assert excinfo.value.code == "invalid_asset"
    assert "invalid LUT" in excinfo.value.message


def test_parse_cube_rejects_a_missing_file(tmp_path: Path) -> None:
    """An unreadable cube is an invalid asset, never a silent skip."""
    with pytest.raises(EngineError) as excinfo:
        parse_cube(tmp_path / "missing.cube")

    assert excinfo.value.code == "invalid_asset"


def test_resolve_lut_file_stays_inside_the_pool(tmp_path: Path) -> None:
    """A safe reference resolves, a missing one returns ``None``."""
    _write_cube(tmp_path / "cool.cube")
    (tmp_path / "nested").mkdir()
    _write_cube(tmp_path / "nested" / "warm.cube")

    assert resolve_lut_file("cool.cube", tmp_path) == (tmp_path / "cool.cube").resolve()
    assert (
        resolve_lut_file("nested/warm.cube", tmp_path)
        == (tmp_path / "nested" / "warm.cube").resolve()
    )
    assert resolve_lut_file("missing.cube", tmp_path) is None


@pytest.mark.parametrize("relative", ["../secret.cube", "nested/../../secret.cube"])
def test_resolve_lut_file_rejects_traversal(tmp_path: Path, relative: str) -> None:
    """A relative ``..`` segment never escapes the engine-owned root."""
    with pytest.raises(EngineError) as excinfo:
        resolve_lut_file(relative, tmp_path)

    assert excinfo.value.code == "asset_invalid"


def test_resolve_lut_file_rejects_an_absolute_path(tmp_path: Path) -> None:
    """Profiles name pool members, not arbitrary filesystem paths."""
    outside = _write_cube(tmp_path.parent / "outside.cube")

    with pytest.raises(EngineError) as excinfo:
        resolve_lut_file(str(outside), tmp_path)

    assert excinfo.value.code == "asset_invalid"


def test_resolve_lut_file_rejects_a_symlink_escape(tmp_path: Path) -> None:
    """A symlink inside the pool cannot point at a file outside it."""
    outside = _write_cube(tmp_path.parent / "outside.cube")
    root = tmp_path / "pool"
    root.mkdir()
    (root / "link.cube").symlink_to(outside)

    with pytest.raises(EngineError) as excinfo:
        resolve_lut_file("link.cube", root)

    assert excinfo.value.code == "asset_invalid"


def test_lut_display_name_is_pool_relative(tmp_path: Path) -> None:
    """The manifest records a stable pool-relative name."""
    path = tmp_path / "nested" / "cool.cube"
    path.parent.mkdir()
    _write_cube(path)

    assert lut_display_name(path, tmp_path) == "nested/cool.cube"


def test_lut_root_is_a_package_asset_directory() -> None:
    """The production pool lives next to the code, not in a caller directory."""
    root = lut_root()

    assert root.name == "luts"
    assert root.parent.name == "assets"
    assert root.is_dir()


def test_cube_filter_quotes_and_escapes_the_path(tmp_path: Path) -> None:
    """FFmpeg filter values are single-quoted and internal quotes escaped."""
    path = tmp_path / "it's.cube"

    rendered = cube_filter(path)

    assert rendered == f"lut3d=file='{str(path).replace(chr(39), chr(92) + chr(39))}'"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (_source(), None),
        (
            _source(pix_fmt="yuv420p"),
            "scale=in_color_matrix=bt709:out_color_matrix=bt709:"
            "in_range=tv:out_range=tv,format=yuv420p",
        ),
        (
            _source(pix_fmt="yuv420p", color_range="tv"),
            "scale=in_color_matrix=bt709:out_color_matrix=bt709:"
            "in_range=tv:out_range=tv,format=yuv420p",
        ),
        (_source(pix_fmt="yuv420p", color_range="tv", colorspace="bt709"), None),
        (
            _source(pix_fmt="yuvj420p", color_range="pc", colorspace="bt709"),
            "scale=in_color_matrix=bt709:out_color_matrix=bt709:"
            "in_range=pc:out_range=tv,format=yuv420p",
        ),
        (
            _source(pix_fmt="yuv420p10le", color_range="pc"),
            "scale=in_color_matrix=bt709:out_color_matrix=bt709:"
            "in_range=pc:out_range=tv,format=yuv420p",
        ),
        (
            _source(pix_fmt="yuv444p"),
            "scale=in_color_matrix=bt709:out_color_matrix=bt709:"
            "in_range=tv:out_range=tv,format=yuv420p",
        ),
        (
            _source(pix_fmt="yuv420p", color_range="tv", colorspace="smpte170m"),
            "scale=in_color_matrix=smpte170m:out_color_matrix=bt709:"
            "in_range=tv:out_range=tv,format=yuv420p",
        ),
        (
            # FFmpeg 7 scale has no bt470bg name; PAL must map to smpte170m.
            _source(pix_fmt="yuv420p", color_range="tv", colorspace="bt470bg"),
            "scale=in_color_matrix=smpte170m:out_color_matrix=bt709:"
            "in_range=tv:out_range=tv,format=yuv420p",
        ),
        (
            _source(pix_fmt="yuv420p", color_range="tv", colorspace="bt2020nc"),
            "scale=in_color_matrix=bt2020:out_color_matrix=bt709:"
            "in_range=tv:out_range=tv,format=yuv420p",
        ),
        (
            _source(pix_fmt="yuv420p", color_range="tv", colorspace="bt2020c"),
            "scale=in_color_matrix=bt2020:out_color_matrix=bt709:"
            "in_range=tv:out_range=tv,format=yuv420p",
        ),
        (_source(pix_fmt="rgb24"), f"format={CANONICAL_PIX_FMT}"),
    ],
)
def test_canonical_scale_filter_normalizes_only_noncanonical_sources(
    source: MediaInfo,
    expected: str | None,
) -> None:
    """Full-range, non-709 and 10-bit inputs are converted before color math."""
    assert canonical_scale_filter(source) == expected
