"""Unit regressions for class geometry expectations and the size contract."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.qc.expectations import expected_geometry
from video_uniq_engine.render.resolution_class import (
    RESOLUTION_CLASSES,
    FULL_HD_1080x1920,
    HD_720x1280,
)
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import (
    CAP_HIT_RATIO,
    DEFAULT_MAX_OUTPUT_BYTES,
    MAX_SIZE_RATIO,
    Geometry,
    QcProfile,
    output_size_limit,
    output_size_verdict,
)


def _source(width: int, height: int, rotation: int = 0) -> MediaInfo:
    """Build a source description of the requested size and rotation."""
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=2.0,
        width=width,
        height=height,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=2.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        rotation=rotation,
        size_bytes=1_000_000,
    )


@pytest.mark.parametrize(
    ("width", "height", "rotation"),
    [
        (720, 1280, 0),
        (1080, 1920, 0),
        (240, 320, 90),
        (1920, 1080, 0),
        (321, 241, 0),
    ],
)
@pytest.mark.parametrize("resolution_class", RESOLUTION_CLASSES)
def test_expected_geometry_is_the_profile_class_not_the_source(
    width: int,
    height: int,
    rotation: int,
    resolution_class: object,
) -> None:
    """The class frame wins for any source size and display rotation."""
    class_geometry = Geometry(width=resolution_class.width, height=resolution_class.height)
    profile = QcProfile(expected_geometry=class_geometry)

    assert expected_geometry(_source(width, height, rotation), profile) == (
        resolution_class.width,
        resolution_class.height,
    )


def test_both_class_frames_are_nine_by_sixteen_and_even() -> None:
    """QC only ever expects the two admitted class frames."""
    assert (FULL_HD_1080x1920.width, FULL_HD_1080x1920.height) == (1080, 1920)
    assert (HD_720x1280.width, HD_720x1280.height) == (720, 1280)
    for resolution_class in RESOLUTION_CLASSES:
        assert resolution_class.width * 16 == resolution_class.height * 9
        assert resolution_class.width % 2 == 0
        assert resolution_class.height % 2 == 0


def test_size_contract_keeps_the_strict_limit_and_cap_hit_flag() -> None:
    """The class change does not alter the strict size policy or its flag."""
    source_size = 20_000_000
    limit = min(DEFAULT_MAX_OUTPUT_BYTES, MAX_SIZE_RATIO * source_size)

    assert DEFAULT_MAX_OUTPUT_BYTES == 50_000_000
    assert MAX_SIZE_RATIO == 2
    assert output_size_limit(DEFAULT_MAX_OUTPUT_BYTES, source_size) == limit

    facts, reason = output_size_verdict(
        actual_size_bytes=limit,
        source_size_bytes=source_size,
        max_output_bytes=DEFAULT_MAX_OUTPUT_BYTES,
        max_output_bytes_source="default",
    )
    assert reason == "output_too_large"
    assert facts["limit_bytes"] == limit

    below = int(limit * CAP_HIT_RATIO)
    facts, reason = output_size_verdict(
        actual_size_bytes=below,
        source_size_bytes=source_size,
        max_output_bytes=DEFAULT_MAX_OUTPUT_BYTES,
        max_output_bytes_source="default",
    )
    assert reason is None
    assert facts["cap_hit"] is True

    facts, reason = output_size_verdict(
        actual_size_bytes=None,
        source_size_bytes=source_size,
        max_output_bytes=DEFAULT_MAX_OUTPUT_BYTES,
        max_output_bytes_source="default",
    )
    assert reason == "output_size_unreadable"
    assert facts["cap_hit"] is False
