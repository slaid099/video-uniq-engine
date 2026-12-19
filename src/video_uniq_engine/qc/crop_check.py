"""Cropdetect check against the planned geometry and declared bars."""

from __future__ import annotations

from video_uniq_engine.qc import metrics
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import QcCheck

__all__ = ["crop_check"]

_MIN_EDGE_FRAME = 16
_EDGE_TOLERANCE = 2


def crop_check(output: MediaInfo, video: metrics.VideoMetrics, profile: QcProfile) -> QcCheck:
    """Compare the detected content box with the expected geometry and bars."""
    expect = profile.expect or QcExpectations()
    if min(output.width, output.height) < _MIN_EDGE_FRAME:
        return QcCheck(
            name="crop",
            status="skip",
            reason="frame_too_small",
            details="a frame below 16 px cannot be crop-detected reliably",
        )
    crop = video.crop
    if crop is None or crop[0] <= 0 or crop[1] <= 0:
        return QcCheck(
            name="crop",
            status="skip",
            reason="cropdetect_unavailable",
            details="cropdetect returned no usable content box",
        )
    expected = expect.size
    width = expected.width if expected is not None else output.display_width
    height = expected.height if expected is not None else output.display_height
    return _crop_verdict(crop, width, height, profile)


def _crop_verdict(
    crop: tuple[int, int, int, int],
    width: int,
    height: int,
    profile: QcProfile,
) -> QcCheck:
    """Classify a detected content box against the expected frame and bars."""
    expect = profile.expect or QcExpectations()
    margins = (
        crop[2],
        max(0, width - (crop[2] + crop[0])),
        crop[3],
        max(0, height - (crop[3] + crop[1])),
    )
    values: dict[str, float | int | str | bool | None] = {
        "crop": f"{crop[0]}x{crop[1]}+{crop[2]}+{crop[3]}",
        "expected": f"{width}x{height}",
        "margins_left_top_right_bottom": ",".join(str(value) for value in margins),
    }
    if _matches(crop, width, height):
        return _crop_result(True, "detected content box matches the expected frame", values)
    if expect.bars != "none" or expect.dark_corners:
        return _crop_result(
            True,
            "intentional bars or dark edges explain the detected content box",
            values,
        )
    if not _symmetric(margins):
        return _crop_result(
            True,
            "an off-centre content box is dark picture content, not an edge bar",
            values,
        )
    return _crop_result(False, "unexpected cropping or black edging", values)


def _matches(crop: tuple[int, int, int, int], width: int, height: int) -> bool:
    """Return whether a content box equals the expected frame within tolerance."""
    return (
        abs(crop[0] - width) <= _EDGE_TOLERANCE
        and abs(crop[1] - height) <= _EDGE_TOLERANCE
        and crop[2] <= _EDGE_TOLERANCE
        and crop[3] <= _EDGE_TOLERANCE
    )


def _crop_result(
    ok: bool,
    details: str,
    values: dict[str, float | int | str | bool | None],
) -> QcCheck:
    """Build the final crop check."""
    return QcCheck(
        name="crop",
        status="pass" if ok else "fail",
        details=details,
        metrics=values,
    )


def _symmetric(margins: tuple[int, int, int, int]) -> bool:
    """Return whether opposite edge margins match like real letterbox bars."""
    left, right, top, bottom = margins
    return abs(left - right) <= _EDGE_TOLERANCE and abs(top - bottom) <= _EDGE_TOLERANCE
