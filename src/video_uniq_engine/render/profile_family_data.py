"""Calibrated approved profile family data.

The v0.1.0 ranges were validated on the 12-video real corpus at
``calibration/reports/v0.1.0/summary.json`` and approved for production by the
user on 2026-12-20. The v0.2.0 solo families were validated by the integrity
sweep and ladders at ``calibration/reports/v0.2.0/evidence.json`` and approved
by the user on 2026-12-23. The v0.3.0 solo families use the one-clip
three-value ladders at ``calibration/reports/v0.3.0/evidence.json``; the user
set their approved upper bounds on 2026-12-27 and accepted the SELF-BLUR
``pip_composite`` album on 2026-12-28. Approval records live under
``calibration/approvals``.
"""

from __future__ import annotations

from typing import Any

from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.profile.models import ProfileFamily

__all__ = ["FAMILIES"]

_V01_EVIDENCE = "calibration/reports/v0.1.0/summary.json"
_V02_EVIDENCE = "calibration/reports/v0.2.0/evidence.json"
_V03_EVIDENCE = "calibration/reports/v0.3.0/evidence.json"


def _effect(name: str, **params: Any) -> ProfileEffect:
    return ProfileEffect(name=name, params=params)


def _family(
    family_id: str,
    budget: float,
    *effects: ProfileEffect,
    evidence: str = _V01_EVIDENCE,
    description: str = "",
) -> ProfileFamily:
    return ProfileFamily(
        id=family_id,
        effects=effects,
        status="approved",
        evidence=evidence,
        budget=budget,
        description=description,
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

_CONTRAST = _effect("contrast", contrast_min=0.94, contrast_max=1.06)
_GAMMA = _effect("gamma", gamma_min=0.94, gamma_max=1.06)
_AUDIO_RATE = _effect("audio_rate", audio_rate_min=0.97, audio_rate_max=1.03)
_AUDIO_MIDRANGE = _effect(
    "audio_midrange",
    audio_midrange_probability_min=0.2,
    audio_midrange_probability_max=0.4,
    audio_midrange_min=-2.0,
    audio_midrange_max=2.0,
    audio_midrange_frequency=1000,
    audio_midrange_q=1.0,
)
_AUDIO_ECHO = _effect(
    "audio_echo",
    audio_echo_probability_min=0.15,
    audio_echo_probability_max=0.3,
    audio_echo_delay_min=40,
    audio_echo_delay_max=80,
    audio_echo_decay_min=0.02,
    audio_echo_decay_max=0.05,
    audio_echo_in_gain=0.5,
    audio_echo_out_gain=0.8,
)
_OVERLAY_MAX = _effect(
    "overlay",
    overlay_probability_min=1.0,
    overlay_probability_max=1.0,
    overlay_opacity_min=0.15,
    overlay_opacity_max=0.35,
    overlay_scale_min=0.8,
    overlay_scale_max=1.2,
    overlay_position="full",
    overlay_chromakey_enabled=True,
    overlay_chromakey_color="0x000000",
    overlay_chromakey_similarity=0.05,
    overlay_require_asset=True,
)
_SEGMENT_SPEED = _effect(
    "segment_speed",
    intensity_min=0.04,
    intensity_max=0.08,
    factor_min=0.9,
    factor_max=1.1,
    distribution="uniform",
)
_SPEED = _effect("speed", speed_min=0.95, speed_max=1.05)
_FRAME_REPEAT = _effect(
    "frame_repeat",
    frame_repeat_probability_min=0.1,
    frame_repeat_probability_max=0.25,
)
_ROTATE = _effect("rotate", rotate_min=-180.0, rotate_max=4.0)
_ROTATION_WOBBLE = _effect(
    "rotation_wobble",
    rotation_wobble_depth_min=0.0,
    rotation_wobble_depth_max=2.0,
    rotation_wobble_duration_intensity_min=1.0,
    rotation_wobble_duration_intensity_max=1.0,
    rotation_wobble_gap_intensity_min=1.0,
    rotation_wobble_gap_intensity_max=1.0,
)
_PIP_COMPOSITE = _effect(
    "pip_composite",
    pip_skip_min=0.0,
    pip_skip_max=0.0,
    pip_scale_min=0.85,
    pip_scale_max=0.85,
    pip_composite_mode="self_blur",
    pip_self_blur_scale_min=0.85,
    pip_self_blur_scale_max=0.85,
    pip_self_blur_zoom_min=1.10,
    pip_self_blur_zoom_max=1.30,
    pip_self_blur_blur_sigma_min=30.0,
    pip_self_blur_blur_sigma_max=50.0,
    pip_require_asset=False,
)

FAMILIES: tuple[ProfileFamily, ...] = (
    _family("family/color", 0.036226, _HUE),
    _family("family/grain", 0.134251, _GRAIN),
    _family("family/microgeometry", 0.464520, _CROP),
    _family("family/audio", 0.011619, *_AUDIO),
    _family("family/encoding", 0.038844, _ENCODING),
    _family("family/color-grain", 0.054104, _HUE_SAFE, _GRAIN_SAFE),
    _family("family/microgeometry-encoding", 0.447273, _CROP_SAFE, _ENCODING_SAFE),
    _family("family/color-grain-audio", 0.054892, _HUE_SAFE, _GRAIN_SAFE, *_AUDIO),
    _family(
        "family/color-grade",
        0.0,
        _CONTRAST,
        _GAMMA,
        evidence=_V02_EVIDENCE,
        description=(
            "Contrast and gamma grade inside the 0.94-1.06 ladder endpoints; "
            "integrity sweep passed."
        ),
    ),
    _family(
        "family/audio-rate",
        0.0,
        _AUDIO_RATE,
        evidence=_V02_EVIDENCE,
        description="Audio rate shift inside 0.97-1.03; integrity sweep passed.",
    ),
    _family(
        "family/audio-midrange-echo",
        0.0,
        _AUDIO_MIDRANGE,
        _AUDIO_ECHO,
        evidence=_V02_EVIDENCE,
        description=(
            "Midrange and echo probabilities inside the four-step ladder; integrity sweep passed."
        ),
    ),
    _family(
        "family/overlay-max",
        0.0,
        _OVERLAY_MAX,
        evidence=_V02_EVIDENCE,
        description=(
            "Overlay with apply probability 1.00 and the calibrated asset; integrity sweep passed."
        ),
    ),
    _family(
        "family/segment-speed",
        0.0,
        _SEGMENT_SPEED,
        evidence=_V02_EVIDENCE,
        description=(
            "Segment speed factor 0.90-1.10, intensity 0.04-0.08, uniform; integrity sweep passed."
        ),
    ),
    _family(
        "family/speed",
        0.0,
        _SPEED,
        evidence=_V02_EVIDENCE,
        description="Speed factor 0.95-1.05; integrity sweep passed.",
    ),
    _family(
        "family/frame-repeat",
        0.0,
        _FRAME_REPEAT,
        evidence=_V02_EVIDENCE,
        description=(
            "Frame repeat probability 0.10-0.25; 0.25 visually accepted; integrity sweep passed."
        ),
    ),
    _family(
        "family/rotate",
        0.0,
        _ROTATE,
        evidence=_V03_EVIDENCE,
        description=(
            "Rotate inside [-180.0, 4.0] degrees; the user approved 4.0 as the visual "
            "upper bound on the 2026-12-27 ladder."
        ),
    ),
    _family(
        "family/rotation-wobble",
        0.0,
        _ROTATION_WOBBLE,
        evidence=_V03_EVIDENCE,
        description=(
            "Rotation wobble depth inside [0.0, 2.0] degrees with unit duration and gap "
            "intensity; the user approved 2.0 as the upper bound on the 2026-12-27 ladder."
        ),
    ),
    _family(
        "family/pip-composite",
        0.0,
        _PIP_COMPOSITE,
        evidence=_V03_EVIDENCE,
        description=(
            "SELF-BLUR pip_composite from the same clip without assets: foreground scale "
            "0.85 is the strength upper bound, zoom 1.10-1.30, blur sigma 30.0-50.0; the "
            "user accepted the weak album on 2026-12-28."
        ),
    ),
)
