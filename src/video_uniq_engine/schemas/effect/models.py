"""Effect planning data models shared by the registry and render layer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from video_uniq_engine.schemas.media.assets import OverlayAssetPool
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry, QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect, Segment

__all__ = [
    "AssetInput",
    "AudioReplacePrepass",
    "DctPrepass",
    "EffectContext",
    "EffectDefinition",
    "EffectPlan",
    "EffectPlanner",
    "EncodingSettings",
    "ProfilePlan",
]


@dataclass(frozen=True)
class AssetInput:
    """One additional FFmpeg input owned by a compositing plan.

    ``input_index`` is the plan-local FFmpeg input number starting at one.
    The composer rewrites it to the global input index of the render command.
    ``loop`` selects the FFmpeg input loop policy, while ``trim`` records the
    planned output trim in seconds; the graph itself performs that trim.
    """

    path: Path
    input_index: int
    loop: Literal["none", "stream"] = "none"
    trim: float | None = None

    def __post_init__(self) -> None:
        """Reject an input that cannot be addressed by an FFmpeg graph."""
        if self.input_index < 1:
            raise ValueError("asset input index must be positive")
        if self.trim is not None and self.trim <= 0:
            raise ValueError("asset trim must be positive")


@dataclass(frozen=True)
class DctPrepass:
    """Resolved streaming DCT pre-pass parameters for the render service.

    The pre-pass runs two FFmpeg processes around a bounded NumPy frame pipe.
    Every value is drawn during planning so the manifest and the rendered
    output describe the same decision.
    """

    block_size: int
    strength: float
    freq_threshold: float
    seed: int
    width: int
    height: int
    fps: float
    video_duration: float
    has_audio: bool
    input_matrix: str
    input_range: str


@dataclass(frozen=True)
class AudioReplacePrepass:
    """Resolved external audio replacement for one FFmpeg pre-pass.

    The pre-pass loops the selected asset, copies the source video and
    normalizes the replacement to the declared output properties, so the main
    render still sees one audio stream with the source sample rate and layout.
    """

    asset_path: Path
    asset_id: str
    asset_sha256: str
    asset_duration: float
    asset_sample_rate: int | None
    asset_channels: int | None
    asset_channel_layout: str | None
    source_sample_rate: int | None
    source_channels: int | None
    source_channel_layout: str | None
    output_sample_rate: int
    output_channels: int
    output_channel_layout: str | None
    duration: float
    strength: float
    probability: float
    roll: float
    skip_threshold: float
    skip_roll: float
    required: bool

    def mixes_source(self) -> bool:
        """Return whether the pre-pass must mix the source and asset tracks."""
        return 0.0 < self.strength < 1.0 and self.source_sample_rate is not None

    def audio_filter(self) -> str:
        """Return the filter that normalizes the asset and optionally mixes it."""
        if not self.mixes_source():
            return self._asset_filter()
        branch = self._mix_branch()
        weights = f"{1.0 - self.strength:.6f} {self.strength:.6f}"
        return (
            f"[0:a]{branch}[ar0];"
            f"[1:a]{branch}[ar1];"
            f"[ar0][ar1]amix=inputs=2:weights='{weights}':duration=longest:normalize=0,"
            f"apad,atrim=duration={self.duration:.6f},asetpts=PTS-STARTPTS[aout]"
        )

    def _asset_filter(self) -> str:
        """Return the donor asset resample to the source sample rate and layout."""
        audio_filter = f"aresample=osr={self.output_sample_rate}"
        if self.output_channel_layout is not None:
            audio_filter = f"{audio_filter}:ochl={self.output_channel_layout}"
        return audio_filter

    def _mix_branch(self) -> str:
        """Return one mix input normalized to the declared rate and layout."""
        branch = f"{self._asset_filter()},aformat=sample_rates={self.output_sample_rate}"
        if self.output_channel_layout is not None:
            branch = f"{branch}:channel_layouts={self.output_channel_layout}"
        return branch


@dataclass(frozen=True)
class EffectContext:
    """Read-only facts an effect planner needs to build its plan.

    ``geometry`` is the actual frame size entering this stage. It is ``None``
    for the first stage, where the source frame is used, and carries the
    previous plan's output for every later stage. ``canonical`` is true once an
    earlier stage has already converted the frame to the engine color contract,
    so later pixel stages must not repeat that conversion. ``input_frames`` is
    the exact frame count of the stage input when the source or a preceding
    plan reported one, and ``input_fps`` is its effective frame rate; timeline
    effects prefer both over a duration formula or the source rate.
    ``input_audio_duration`` is the audio length entering the stage, so an
    effect that leaves audio untouched expects that length, not the video one.
    ``constant_frame_rate`` is false once an earlier stage produced a VFR
    timeline: a speed stage must then keep the donor ``setpts`` timing instead
    of snapping the stream to one output rate.
    """

    source: MediaInfo
    input_duration: float
    seed: int
    strip_fps: bool
    has_audio: bool
    geometry: Geometry | None = None
    canonical: bool = False
    input_frames: int | None = None
    input_fps: float | None = None
    input_audio_duration: float | None = None
    constant_frame_rate: bool = True
    profile_id: str | None = None
    overlay_pool: OverlayAssetPool | None = None


@dataclass(frozen=True)
class EncodingSettings:
    """Resolved output encoder settings carried from planning to FFmpeg.

    The defaults reproduce the engine's fixed output contract: libx264 with
    ``veryfast``, CRF 18, AAC 192 kbps and ``+faststart``. An ``encoding``
    effect replaces them with its resolved values; a profile without one
    keeps the defaults unchanged.
    """

    crf: int = 18
    preset: str = "veryfast"
    audio_bitrate: int = 192
    faststart: bool = True


@dataclass(frozen=True)
class EffectPlan:
    """One effect stage: optional timing map, graphs and QC expectations.

    ``prepass_filter_complex`` is a separate FFmpeg pass over the source file
    that runs before the composed ``filter_complex``. At most one effect per
    profile may declare it, and only as the first effect of the recipe.
    ``prepass_dct`` is the streaming NumPy variant of that pre-pass. It is
    mutually exclusive with ``prepass_filter_complex``.
    ``applied_effects`` carries per-effect manifest entries when one stage
    merges several registry effects, such as the color, texture and frequency
    waves. ``extra_inputs`` lists additional media files consumed by one
    compositing stage; they are addressed locally as ``[1:v]``, ``[2:v]`` and
    the stage must return ``[vout2]`` instead of ``[vout]``.
    ``source_start`` and ``source_duration`` are FFmpeg input-option trims
    (``-ss``/``-t``) owned by a ``time_trim`` plan. ``encoding`` carries the
    resolved output encoder settings when an ``encoding`` effect is present.
    """

    segments: tuple[Segment, ...] | None
    filter_complex: str | None
    expected_duration: float
    geometry: Geometry | None
    qc_profile: QcProfile
    prepass_filter_complex: str | None = None
    prepass_dct: DctPrepass | None = None
    prepass_audio: AudioReplacePrepass | None = None
    applied_effects: tuple[AppliedEffect, ...] | None = None
    extra_inputs: tuple[AssetInput, ...] = ()
    source_start: float = 0.0
    source_duration: float | None = None
    provides_audio: bool = False
    encoding: EncodingSettings | None = None


EffectPlanner = Callable[[EffectContext, Any], EffectPlan]


@dataclass(frozen=True)
class EffectDefinition:
    """Typed parameters, planner and frame contract of one registered effect."""

    params_model: type[BaseModel]
    planner: EffectPlanner
    normalizes_geometry: bool = False
    group: str | None = None
    qc_expectations: QcExpectations | None = None


@dataclass(frozen=True)
class ProfilePlan:
    """All effects of one profile planned in order."""

    plans: tuple[EffectPlan, ...]
    segments: tuple[Segment, ...] | None
    expected_duration: float
    qc_profile: QcProfile
    effects: tuple[AppliedEffect, ...]
    prepass_filter_complex: str | None = None
    prepass_dct: DctPrepass | None = None
    prepass_audio: AudioReplacePrepass | None = None
    source_start: float = 0.0
    source_duration: float | None = None
    frame_map: tuple[int, ...] | None = None
    time_map_digest: str | None = None
    provides_audio: bool = False
    encoding: EncodingSettings | None = None
