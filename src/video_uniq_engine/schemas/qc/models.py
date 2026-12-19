"""Effect-declared QC expectations: timing, geometry and audio presence."""

from __future__ import annotations

import math
from typing import Literal, Self

from pydantic import Field, model_validator

from video_uniq_engine.schemas.common.models import StrictModel

__all__ = [
    "DEFAULT_FACE_CONFIDENCE_RATIO_MIN",
    "DEFAULT_FACE_MATCH_RATIO_MIN",
    "DEFAULT_FACE_MAX_WIDTH",
    "DEFAULT_FACE_PSNR_MIN",
    "DEFAULT_FACE_SAMPLE_FPS",
    "DEFAULT_FACE_SSIM_MIN",
    "DEFAULT_PSNR_MIN",
    "DEFAULT_SSIM_MIN",
    "DEFAULT_VMAF_MIN",
    "FLOOR_FACE_CONFIDENCE_RATIO_MIN",
    "FLOOR_FACE_MATCH_RATIO_MIN",
    "FLOOR_FACE_PSNR_MIN",
    "FLOOR_FACE_SSIM_MIN",
    "FLOOR_PSNR_MIN",
    "FLOOR_SSIM_MIN",
    "FLOOR_VMAF_MIN",
    "FrameTimeline",
    "Geometry",
    "OutputColor",
    "QcExpectations",
    "QcProfile",
    "QcThresholdOverrides",
    "SolidWindow",
]

# Runtime guard defaults are calibrated on the 12-video real corpus rendered
# with ``uniq/segment-speed-v1``: worst SSIM 0.988, PSNR 43.9 dB, VMAF 98.05.
# The thresholds sit safely below those minima (about 9%, 31% and 18% margin)
# so legitimate renders pass while a visibly corrupted picture fails.
DEFAULT_SSIM_MIN = 0.90
DEFAULT_PSNR_MIN = 30.0
DEFAULT_VMAF_MIN = 80.0
# Face thresholds use the same margin against the corpus minima (mean crop
# SSIM 0.8068, crop PSNR 20.31 dB, matched share 0.667, confidence ratio 0.73):
# a vanished or strongly distorted face misses them, partial detections and
# mild motion during the production transform keep a clear safety margin.
DEFAULT_FACE_SSIM_MIN = 0.70
DEFAULT_FACE_PSNR_MIN = 18.0
DEFAULT_FACE_MATCH_RATIO_MIN = 0.60
DEFAULT_FACE_CONFIDENCE_RATIO_MIN = 0.50
DEFAULT_FACE_SAMPLE_FPS = 1.0
DEFAULT_FACE_MAX_WIDTH = 320
# Hard floors for both profiles and per-effect overrides. A profile cannot
# lower a guard toward a disabled zero threshold; an effect whose visual
# transform makes a metric inapplicable must declare that explicitly on its
# definition (VMAF only) instead of relaxing the numeric bound.
FLOOR_SSIM_MIN = 0.25
FLOOR_PSNR_MIN = 5.0
FLOOR_VMAF_MIN = 1.0
FLOOR_FACE_SSIM_MIN = 0.50
FLOOR_FACE_PSNR_MIN = 10.0
FLOOR_FACE_MATCH_RATIO_MIN = 0.30
FLOOR_FACE_CONFIDENCE_RATIO_MIN = 0.25


class Geometry(StrictModel):
    """Expected frame size of a rendered output."""

    width: int = Field(gt=0)
    height: int = Field(gt=0)


class OutputColor(StrictModel):
    """Expected pixel format, range and matrix of a color-wave output."""

    pixel_format: str = "yuv420p"
    color_range: Literal["tv", "pc"] = "tv"
    colorspace: str = "bt709"


class SolidWindow(StrictModel):
    """A deliberate solid-color stretch in the rendered timeline."""

    start: float = Field(ge=0.0)
    end: float = Field(gt=0.0)

    @model_validator(mode="after")
    def _validate_order(self) -> Self:
        if self.end <= self.start:
            raise ValueError("end must be greater than start")
        return self


class FrameTimeline(StrictModel):
    """Maps an output timestamp back to the stage-input frame timeline.

    A repeat maps every full input block through ``frame_map``; a time blend
    drops the first input frame, so its first output frame is source frame one.
    ``output_fps`` differs from ``source_fps`` only when speed scaled timestamps.
    """

    source_fps: float = Field(gt=0.0)
    output_fps: float = Field(gt=0.0)
    drop_first: bool = False
    block: int = Field(default=0, ge=0)
    frame_map: tuple[int, ...] = ()

    @model_validator(mode="after")
    def _validate_mapping(self) -> Self:
        """Require a complete, non-negative map for every repeating block."""
        if self.block == 0 and self.frame_map:
            raise ValueError("frame map requires a positive block length")
        if self.block > 0 and len(self.frame_map) != self.block:
            raise ValueError("frame map length must equal the block length")
        if any(index < 0 or index >= self.block for index in self.frame_map):
            raise ValueError("frame map index must stay inside its block")
        return self

    def map_time(self, time: float) -> float:
        """Return the source-timeline timestamp of one output timestamp."""
        frame = max(0, math.floor(time * self.output_fps + 1e-9))
        if self.block:
            frame = (frame // self.block) * self.block + self.frame_map[frame % self.block]
        if self.drop_first:
            frame += 1
        return frame / self.source_fps


class QcExpectations(StrictModel):
    """Technical picture, timing and audio expectations of an effect stage.

    ``bars`` declares intentional letterbox or pillarbox padding, ``static``
    and ``flicker`` mark expected temporal behaviour, and ``dark_corners``
    marks effects such as ``vignette`` whose dark edges are not empty corners.
    ``size`` and ``duration`` state the planned output contract; ``no_audio``
    and the two audio flags cover an intentionally silent or clipped track.
    """

    size: Geometry | None = None
    duration: float | None = Field(default=None, gt=0.0)
    bars: Literal["none", "letterbox", "pillarbox", "both"] = "none"
    static: bool = False
    no_audio: bool = False
    dark_corners: bool = False
    flicker: bool = False
    black_frames: bool = False
    audio_silence: bool = False
    audio_clipping: bool = False


class QcThresholdOverrides(StrictModel):
    """Explicit per-effect guard threshold overrides.

    An effect whose intended visual transform is far from the source may relax
    numeric comparison thresholds explicitly for its profile. ``None`` means
    no override; SSIM, PSNR and face thresholds still reject ``None``, zero and
    negative values, so a profile cannot silently disable those checks.
    """

    ssim_min: float | None = Field(default=None, ge=FLOOR_SSIM_MIN, le=1.0)
    psnr_min: float | None = Field(default=None, ge=FLOOR_PSNR_MIN)
    vmaf_min: float | None = Field(default=None, ge=FLOOR_VMAF_MIN, le=100.0)
    face_ssim_min: float | None = Field(default=None, ge=FLOOR_FACE_SSIM_MIN, le=1.0)
    face_psnr_min: float | None = Field(default=None, ge=FLOOR_FACE_PSNR_MIN)
    face_match_ratio_min: float | None = Field(
        default=None,
        ge=FLOOR_FACE_MATCH_RATIO_MIN,
        le=1.0,
    )
    face_confidence_ratio_min: float | None = Field(
        default=None,
        ge=FLOOR_FACE_CONFIDENCE_RATIO_MIN,
        le=1.0,
    )
    face_sample_fps: float | None = Field(default=None, gt=0.0, le=10.0)
    face_max_width: int | None = Field(default=None, ge=64, le=4096)


class QcProfile(StrictModel):
    """QC expectations declared by one effect plan.

    ``temporal_mapping`` tells QC whether sampled output timestamps map back
    through the segment plan or linearly to the source timeline.
    ``expected_geometry`` overrides the source size when an effect changes it.
    ``audio`` states whether the source audio stream must survive the effect.
    ``intentional_solid_windows`` lists output-time stretches, such as
    micro-cut black flashes, that QC must not report as solid-color defects.
    ``output_color`` pins the pixel format, range and matrix of a color-wave
    output. ``color_adjusted`` marks a profile whose active color filters may
    legitimately turn a colored scene gray. ``frame_timelines`` holds every
    exact output-to-input frame map in profile order, so QC can chain them back
    to the source frame; a profile that also has a segment map sets
    ``frame_comparison`` to ``warn`` because the segment stage re-times the
    stream between those maps. ``frame_count_tolerance`` widens the frame
    count check by the number of frames a decode-accurate input seek may shift.
    ``ssim_min``, ``psnr_min`` and ``vmaf_min`` are always active guard
    thresholds with non-null defaults above hard floors; an effect may relax
    them only down to those floors. The ``face_*`` fields configure sampling
    and the aggregate face guard, so a source without faces skips while a real
    face must survive with matched regions, confidence and crop similarity.
    SSIM, PSNR, VMAF and face thresholds reject ``None`` and values below
    their floors, so a profile cannot silently disable those guards. A
    transform that makes VMAF meaningless (for example an extreme crop or
    edge map) declares ``vmaf_applicable=False`` instead; the VMAF check then
    skips with ``vmaf_not_applicable`` while SSIM, PSNR and face guards stay
    active.
    ``time_alignment="frame_index"`` authorizes frame-index comparisons for a
    frame-preserving retime such as ``segment_speed``; the strict default
    keeps shifted timelines on a reasoned skip.
    """

    temporal_mapping: Literal["segment_map", "identity"] = "identity"
    time_alignment: Literal["strict", "frame_index"] = "strict"
    expected_geometry: Geometry | None = None
    audio: Literal["preserve", "drop"] = "preserve"
    intentional_solid_windows: tuple[SolidWindow, ...] = ()
    output_color: OutputColor | None = None
    color_adjusted: bool = False
    expected_duration: float | None = Field(default=None, gt=0.0)
    expected_frame_count: int | None = Field(default=None, ge=0)
    expected_fps: float | None = Field(default=None, gt=0.0)
    expected_audio_duration: float | None = Field(default=None, gt=0.0)
    expected_audio_streams: int | None = Field(default=None, ge=0)
    expected_audio_sample_rate: int | None = Field(default=None, gt=0)
    expected_audio_channels: int | None = Field(default=None, gt=0)
    expected_audio_channel_layout: str | None = None
    source_start: float = Field(default=0.0, ge=0.0)
    frame_timelines: tuple[FrameTimeline, ...] = ()
    frame_comparison: Literal["exact", "warn"] = "exact"
    frame_count_tolerance: int = Field(default=0, ge=0)
    expect: QcExpectations | None = None
    ssim_min: float = Field(default=DEFAULT_SSIM_MIN, ge=FLOOR_SSIM_MIN, le=1.0)
    psnr_min: float = Field(default=DEFAULT_PSNR_MIN, ge=FLOOR_PSNR_MIN)
    vmaf_min: float = Field(default=DEFAULT_VMAF_MIN, ge=FLOOR_VMAF_MIN, le=100.0)
    vmaf_applicable: bool = True
    face_ssim_min: float = Field(default=DEFAULT_FACE_SSIM_MIN, ge=FLOOR_FACE_SSIM_MIN, le=1.0)
    face_psnr_min: float = Field(default=DEFAULT_FACE_PSNR_MIN, ge=FLOOR_FACE_PSNR_MIN)
    face_match_ratio_min: float = Field(
        default=DEFAULT_FACE_MATCH_RATIO_MIN,
        ge=FLOOR_FACE_MATCH_RATIO_MIN,
        le=1.0,
    )
    face_confidence_ratio_min: float = Field(
        default=DEFAULT_FACE_CONFIDENCE_RATIO_MIN,
        ge=FLOOR_FACE_CONFIDENCE_RATIO_MIN,
        le=1.0,
    )
    face_sample_fps: float = Field(default=DEFAULT_FACE_SAMPLE_FPS, gt=0.0, le=10.0)
    face_max_width: int = Field(default=DEFAULT_FACE_MAX_WIDTH, ge=64, le=4096)
    flicker_ydif: float = Field(default=10.0, gt=0.0)
    flicker_fraction: float = Field(default=0.25, ge=0.0, le=1.0)
    flicker_source_ratio: float = Field(default=2.0, ge=1.0)
    audio_silence_lufs: float = Field(default=-50.0, le=0.0)
    audio_peak_dbfs: float = Field(default=-0.1, le=0.0)
