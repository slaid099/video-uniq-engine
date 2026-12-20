"""Calibrated v0.1.0 approved profile family data.

Ranges were validated on the 12-video real corpus at
``calibration/reports/v0.1.0/summary.json`` and approved for production by the
user on 2026-12-20. The approval record is ``calibration/approvals/v0.1.0.json``.
"""

from __future__ import annotations

from typing import Any

from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.profile.models import ProfileFamily

__all__ = ["FAMILIES"]

_EVIDENCE = "calibration/reports/v0.1.0/summary.json"


def _effect(name: str, **params: Any) -> ProfileEffect:
    return ProfileEffect(name=name, params=params)


def _family(family_id: str, budget: float, *effects: ProfileEffect) -> ProfileFamily:
    return ProfileFamily(
        id=family_id,
        effects=effects,
        status="approved",
        evidence=_EVIDENCE,
        budget=budget,
    )


_HUE = _effect("hue_shift", hue_shift_min=5.0, hue_shift_max=15.0)
_GRAIN = _effect(
    "noise_grain",
    noise_grain_probability_min=0.8,
    noise_grain_probability_max=1.0,
    noise_grain_min=8,
    noise_grain_max=18,
)
_HUE_SAFE = _effect("hue_shift", hue_shift_min=5.0, hue_shift_max=40.0)
_GRAIN_SAFE = _effect(
    "noise_grain",
    noise_grain_probability_min=0.8,
    noise_grain_probability_max=1.0,
    noise_grain_min=8,
    noise_grain_max=12,
)
_CROP = _effect("crop_zoom", crop_zoom_min=5.0, crop_zoom_max=10.0)
_CROP_SAFE = _effect("crop_zoom", crop_zoom_min=5.0, crop_zoom_max=8.0)
_ENCODING_SAFE = _effect(
    "encoding",
    crf_min=24,
    crf_max=26,
    preset="veryfast",
    audio_bitrate_min=96,
    audio_bitrate_max=128,
    faststart=True,
)
_ENCODING = _effect(
    "encoding",
    crf_min=24,
    crf_max=28,
    preset="veryfast",
    audio_bitrate_min=96,
    audio_bitrate_max=128,
    faststart=True,
)
_PITCH = _effect("audio_pitch", audio_pitch_min=0.95, audio_pitch_max=1.05)
_VOLUME = _effect("audio_volume", audio_volume_min=0.9, audio_volume_max=1.02)
_BASS = _effect(
    "audio_bass",
    audio_bass_probability_min=0.8,
    audio_bass_probability_max=1.0,
    audio_bass_min=-2.5,
    audio_bass_max=2.5,
    audio_bass_frequency=100.0,
)
_TREBLE = _effect(
    "audio_treble",
    audio_treble_probability_min=0.8,
    audio_treble_probability_max=1.0,
    audio_treble_min=-2.5,
    audio_treble_max=2.5,
    audio_treble_frequency=3000.0,
)
_WIDEN = _effect(
    "audio_stereo_widen",
    audio_stereo_widen_probability_min=0.8,
    audio_stereo_widen_probability_max=1.0,
    audio_stereo_widen_min=0.8,
    audio_stereo_widen_max=1.4,
)
_LOUDNORM = _effect(
    "loudnorm",
    loudnorm_probability_min=0.85,
    loudnorm_probability_max=1.0,
    loudnorm_i_min=-16.0,
    loudnorm_i_max=-15.0,
    loudnorm_tp_min=-1.5,
    loudnorm_tp_max=-1.0,
    loudnorm_lra_min=9.0,
    loudnorm_lra_max=11.0,
)
_POISON = _effect(
    "audio_spectral_poison",
    audio_spectral_poison_channel_skip_min=0.2,
    audio_spectral_poison_channel_skip_max=0.4,
    audio_spectral_poison_freq_min=17000.0,
    audio_spectral_poison_freq_max=19000.0,
    audio_spectral_poison_noise_level_min=0.001,
    audio_spectral_poison_noise_level_max=0.003,
)
_AUDIO = (_PITCH, _VOLUME, _BASS, _TREBLE, _WIDEN, _LOUDNORM, _POISON)

FAMILIES: tuple[ProfileFamily, ...] = (
    _family("family/color", 0.036226, _HUE),
    _family("family/grain", 0.134251, _GRAIN),
    _family("family/microgeometry", 0.464520, _CROP),
    _family("family/audio", 0.011619, *_AUDIO),
    _family("family/encoding", 0.038844, _ENCODING),
    _family("family/color-grain", 0.054104, _HUE_SAFE, _GRAIN_SAFE),
    _family("family/microgeometry-encoding", 0.447273, _CROP_SAFE, _ENCODING_SAFE),
    _family("family/color-grain-audio", 0.054892, _HUE_SAFE, _GRAIN_SAFE, *_AUDIO),
)
