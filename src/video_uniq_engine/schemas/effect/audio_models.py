"""Resolved audio plans and draws shared by the audio effect modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "AudioChain",
    "AudioDraw",
    "ChorusPlan",
    "CompressionPlan",
    "EqTiltPlan",
    "FlangerPlan",
    "ModulationPlan",
    "NoisePlan",
    "QuietBedPlan",
    "ReplaceRolls",
    "RoomReverbPlan",
    "SpectralDraw",
    "SpectralPlan",
    "StereoExpandPlan",
    "TimeWarpPlan",
]


@dataclass(frozen=True)
class TimeWarpPlan:
    """Resolved window grid and output order of one time-warp stage."""

    strength: float
    window: float
    fade: float
    segments: tuple[tuple[float, float], ...]
    swaps: int


@dataclass(frozen=True)
class ChorusPlan:
    """Resolved depth, rate, delay and wet mix of one chorus stage."""

    depth: float
    rate: float
    delay_ms: float
    mix: float


@dataclass(frozen=True)
class CompressionPlan:
    """Resolved threshold, ratio, attack, release and makeup of one stage."""

    threshold_db: float
    ratio: float
    attack_ms: float
    release_ms: float
    makeup_db: float


@dataclass(frozen=True)
class EqTiltPlan:
    """Resolved tilt, pivot and wet share of one spectral tilt stage."""

    tilt_db: float
    pivot_hz: float
    mix: float


@dataclass(frozen=True)
class FlangerPlan:
    """Resolved depth, rate, delay, feedback and wet mix of one flanger stage."""

    depth: float
    rate: float
    delay_ms: float
    feedback: float
    mix: float


@dataclass(frozen=True)
class ModulationPlan:
    """Resolved module values and seeded graph inputs of one modulation stage."""

    depth: float
    rate: float
    echo_decay: float
    reverb_room: float
    compression_ratio: float
    tremolo_depth: float
    tremolo_rate: float


@dataclass(frozen=True)
class QuietBedPlan:
    """Resolved level, chord and modulation of one quiet bed stage."""

    level: float
    root: float
    third: float
    fifth: float
    mod_rate: float
    phase: float
    duration: float
    sample_rate: int
    channel_layout: str


@dataclass(frozen=True)
class NoisePlan:
    """Resolved parameters of one seeded noise mix."""

    level: float
    seed: int
    sample_rate: int
    channel_layout: str
    duration: float
    color: str = "white"


@dataclass(frozen=True)
class SpectralPlan:
    """Resolved parameters of one spectral noise mix."""

    frequency: int
    level: float
    seed: int
    sample_rate: int
    channel_layout: str
    duration: float


@dataclass(frozen=True)
class SpectralDraw:
    """Outcome of the spectral skip/draw stream."""

    plan: SpectralPlan | None = None
    resolved: dict[str, Any] = field(default_factory=dict)
    applied: bool = False
    reason: str | None = None


@dataclass(frozen=True)
class RoomReverbPlan:
    """Resolved decay, pre-delay and wet share of one small-room reverb."""

    decay: float
    pre_delay_ms: float
    mix: float


@dataclass(frozen=True)
class StereoExpandPlan:
    """Resolved extra side gain and wet share of one stereo expand stage."""

    width: float
    mix: float


@dataclass(frozen=True)
class AudioDraw:
    """One resolved audio filter or an explicit machine-readable skip."""

    filter: str | None = None
    resolved: dict[str, Any] = field(default_factory=dict)
    applied: bool = False
    reason: str | None = None
    noise: NoisePlan | None = None
    spectral: SpectralPlan | None = None


@dataclass(frozen=True)
class AudioChain:
    """Filters around the two noise mix points, in donor order."""

    pre_noise: tuple[str, ...] = ()
    noise: NoisePlan | None = None
    post_noise: tuple[str, ...] = ()
    spectral: SpectralPlan | None = None


@dataclass(frozen=True)
class ReplaceRolls:
    """Donor replacement draws: probability, asset skip, channel skip and strength."""

    probability: float
    roll: float
    skip_threshold: float
    skip_roll: float
    strength: float
