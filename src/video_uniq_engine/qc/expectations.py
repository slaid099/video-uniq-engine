"""Resolve effect-declared QC expectations against the probed source."""

from __future__ import annotations

from collections.abc import Sequence

from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import Segment

__all__ = [
    "declared_duration",
    "expected_audio",
    "expected_audio_streams",
    "expected_geometry",
    "mapping_segments",
]


def declared_duration(qc_profile: QcProfile | None) -> float | None:
    """Return the explicit duration contract declared by a QC profile."""
    if qc_profile is None or qc_profile.expect is None:
        return None
    return qc_profile.expect.duration


def mapping_segments(
    source: MediaInfo,
    segments: Sequence[Segment] | None,
    qc_profile: QcProfile | None,
) -> list[Segment]:
    """Return the segment map used for frame sampling and frame-rate QC."""
    if qc_profile is not None and qc_profile.temporal_mapping == "identity":
        if qc_profile.frame_timelines:
            return []
        end = qc_profile.expected_duration or source.timeline_duration
        return [Segment(start=0.0, end=end, speed=1.0)]
    return list(segments or ())


def expected_geometry(source: MediaInfo, qc_profile: QcProfile | None) -> tuple[int, int]:
    """Return the frame size required by the effect-declared QC profile.

    A profile expectation wins, then the explicit plan geometry, then the
    source display size. The display size already includes the FFmpeg
    autorotate, so a rotated source does not produce a false frame-size fail.
    """
    if qc_profile is not None:
        if qc_profile.expect is not None and qc_profile.expect.size is not None:
            geometry = qc_profile.expect.size
            return geometry.width, geometry.height
        if qc_profile.expected_geometry is not None:
            geometry = qc_profile.expected_geometry
            return geometry.width, geometry.height
    return source.display_width, source.display_height


def expected_audio(source: MediaInfo, qc_profile: QcProfile | None) -> bool:
    """Return whether the output must carry an audio stream."""
    return expected_audio_streams(source, qc_profile) > 0


def expected_audio_streams(source: MediaInfo, qc_profile: QcProfile | None) -> int:
    """Return the exact audio stream count required by the QC profile.

    An explicit plan value wins, so ``audio_replace`` can add one stream to a
    silent source. Without one, the source count still describes a
    duration-preserving profile, and ``audio="drop"`` always expects silence.
    """
    if qc_profile is not None:
        if qc_profile.expect is not None and qc_profile.expect.no_audio:
            return 0
        if qc_profile.audio == "drop":
            return 0
        if qc_profile.expected_audio_streams is not None:
            return qc_profile.expected_audio_streams
    return 1 if source.has_audio else 0
