"""Approved v0.7.0 profile families.

The clean audio effects ``audio_eq_tilt``, ``audio_stereo_expand`` and
``audio_room_reverb`` were shown to the user as weak/medium/strong Telegram
albums (message ids 1978, 1983 and 1986) and the strongest variant of each was
approved on 2027-01-01. The combined audio family reuses the v0.6.0 strong
chorus/flanger/compression levers plus the v0.5.0 B-weak and C-25% levers, which
stay approved, and is admitted from the valid ``combo-tune`` report. The
committed evidence is ``calibration/reports/v0.7.0/evidence.json``.
"""

from __future__ import annotations

from typing import Any

from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.profile.models import ProfileFamily

__all__ = ["V070_FAMILIES", "V070_PROFILE_BLUEPRINTS"]

_EVIDENCE = "calibration/reports/v0.7.0/evidence.json"


def _effect(name: str, **params: Any) -> ProfileEffect:
    return ProfileEffect(name=name, params=params)


def _v070_family(
    family_id: str,
    *effects: ProfileEffect,
    description: str,
) -> ProfileFamily:
    return ProfileFamily(
        id=family_id,
        effects=effects,
        status="approved",
        evidence=_EVIDENCE,
        budget=0.0,
        description=description,
    )


# The approved strong eq tilt keeps the shown pivot and lets the strength pair
# (tilt, mix) move from the engine minimum up to the album values only.
_AUDIO_EQ_TILT = _effect(
    "audio_eq_tilt",
    audio_eq_tilt_enabled=True,
    audio_eq_tilt_probability_min=1.0,
    audio_eq_tilt_probability_max=1.0,
    audio_eq_tilt_channel_skip_min=0.0,
    audio_eq_tilt_channel_skip_max=0.0,
    audio_eq_tilt_tilt_db_min=-6.0,
    audio_eq_tilt_tilt_db_max=6.0,
    audio_eq_tilt_pivot_hz_min=1000.0,
    audio_eq_tilt_pivot_hz_max=1000.0,
    audio_eq_tilt_mix_min=0.1,
    audio_eq_tilt_mix_max=1.0,
)

# The approved strong stereo expand keeps the natural side window: width up to
# the shown 0.6 and wet mix up to 0.5, down to the engine minimum.
_AUDIO_STEREO_EXPAND = _effect(
    "audio_stereo_expand",
    audio_stereo_expand_enabled=True,
    audio_stereo_expand_probability_min=1.0,
    audio_stereo_expand_probability_max=1.0,
    audio_stereo_expand_channel_skip_min=0.0,
    audio_stereo_expand_channel_skip_max=0.0,
    audio_stereo_expand_width_min=0.0,
    audio_stereo_expand_width_max=0.6,
    audio_stereo_expand_mix_min=0.1,
    audio_stereo_expand_mix_max=0.5,
)

# The approved strong room reverb pins the shown 45 ms pre-delay and lets decay
# and wet mix move from the engine minimum up to the album values only.
_AUDIO_ROOM_REVERB = _effect(
    "audio_room_reverb",
    audio_room_reverb_enabled=True,
    audio_room_reverb_probability_min=1.0,
    audio_room_reverb_probability_max=1.0,
    audio_room_reverb_channel_skip_min=0.0,
    audio_room_reverb_channel_skip_max=0.0,
    audio_room_reverb_decay_min=0.1,
    audio_room_reverb_decay_max=0.6,
    audio_room_reverb_pre_delay_ms_min=45.0,
    audio_room_reverb_pre_delay_ms_max=45.0,
    audio_room_reverb_mix_min=0.1,
    audio_room_reverb_mix_max=0.4,
)

_COMBINED_AUDIO_CHORUS = _effect(
    "audio_chorus",
    audio_chorus_enabled=True,
    audio_chorus_probability_min=1.0,
    audio_chorus_probability_max=1.0,
    audio_chorus_channel_skip_min=0.0,
    audio_chorus_channel_skip_max=0.0,
    audio_chorus_depth_min=0.1,
    audio_chorus_depth_max=0.6,
    audio_chorus_rate_min=1.0,
    audio_chorus_rate_max=1.0,
    audio_chorus_delay_ms_min=15.0,
    audio_chorus_delay_ms_max=15.0,
    audio_chorus_mix_min=0.1,
    audio_chorus_mix_max=0.45,
)
_COMBINED_AUDIO_FLANGER = _effect(
    "audio_flanger",
    audio_flanger_enabled=True,
    audio_flanger_probability_min=1.0,
    audio_flanger_probability_max=1.0,
    audio_flanger_channel_skip_min=0.0,
    audio_flanger_channel_skip_max=0.0,
    audio_flanger_depth_min=0.1,
    audio_flanger_depth_max=0.6,
    audio_flanger_rate_min=0.5,
    audio_flanger_rate_max=0.5,
    audio_flanger_delay_ms_min=3.0,
    audio_flanger_delay_ms_max=3.0,
    audio_flanger_feedback_min=0.0,
    audio_flanger_feedback_max=0.5,
    audio_flanger_mix_min=0.1,
    audio_flanger_mix_max=0.45,
)
_COMBINED_AUDIO_COMPRESSION = _effect(
    "audio_compression",
    audio_compression_enabled=True,
    audio_compression_probability_min=1.0,
    audio_compression_probability_max=1.0,
    audio_compression_channel_skip_min=0.0,
    audio_compression_channel_skip_max=0.0,
    audio_compression_threshold_db_min=-24.0,
    audio_compression_threshold_db_max=-5.0,
    audio_compression_ratio_min=1.5,
    audio_compression_ratio_max=5.0,
    audio_compression_attack_ms_min=5.0,
    audio_compression_attack_ms_max=50.0,
    audio_compression_release_ms_min=60.0,
    audio_compression_release_ms_max=400.0,
    audio_compression_makeup_db_min=0.0,
    audio_compression_makeup_db_max=4.0,
)
_COMBINED_AUDIO_MODULATION = _effect(
    "audio_modulation",
    audio_modulation_enabled=True,
    audio_modulation_probability_min=1.0,
    audio_modulation_probability_max=1.0,
    audio_modulation_channel_skip_min=0.0,
    audio_modulation_channel_skip_max=0.0,
    audio_modulation_depth_min=0.2,
    audio_modulation_depth_max=0.2,
    audio_modulation_rate_min=4.0,
    audio_modulation_rate_max=4.0,
    audio_modulation_echo_decay_min=0.1,
    audio_modulation_echo_decay_max=0.1,
    audio_modulation_reverb_room_min=0.15,
    audio_modulation_reverb_room_max=0.15,
    audio_modulation_compression_ratio_min=2.5,
    audio_modulation_compression_ratio_max=2.5,
)
_COMBINED_AUDIO_QUIET_BED = _effect(
    "audio_quiet_bed",
    audio_quiet_bed_enabled=True,
    audio_quiet_bed_probability_min=1.0,
    audio_quiet_bed_probability_max=1.0,
    audio_quiet_bed_level_min=0.10,
    audio_quiet_bed_level_max=0.25,
)

V070_FAMILIES: tuple[ProfileFamily, ...] = (
    _v070_family(
        "family/audio-eq-tilt",
        _AUDIO_EQ_TILT,
        description=(
            "Approved strong eq tilt: tilt max 6.0 dB, wet mix max 1.0 and "
            "pivot 1000 Hz pinned to the shown strong album case; values above "
            "the album are excluded and weaker ones stay inside the schema."
        ),
    ),
    _v070_family(
        "family/audio-stereo-expand",
        _AUDIO_STEREO_EXPAND,
        description=(
            "Approved strong stereo expand: width max 0.6 and wet mix max 0.5 "
            "from the shown strong album case; stronger settings are excluded."
        ),
    ),
    _v070_family(
        "family/audio-room-reverb",
        _AUDIO_ROOM_REVERB,
        description=(
            "Approved strong room reverb: decay max 0.6, wet mix max 0.4 and "
            "pre-delay 45 ms pinned to the shown strong album case."
        ),
    ),
    _v070_family(
        "family/audio-chorus-flanger-compression-modulation-quiet-bed",
        _COMBINED_AUDIO_CHORUS,
        _COMBINED_AUDIO_FLANGER,
        _COMBINED_AUDIO_COMPRESSION,
        _COMBINED_AUDIO_MODULATION,
        _COMBINED_AUDIO_QUIET_BED,
        description=(
            "Approved joint audio of v0.6.0 strong chorus/flanger/compression "
            "plus B weak and C level [0.10, 0.25], admitted from the valid "
            "combo-tune report; the judge pass is non-blocking."
        ),
    ),
)

# New profiles stay pinned to explicit families: one profile per new family,
# and combined cascade profiles for every approved new effect and for the
# joint five-audio family.
V070_PROFILE_BLUEPRINTS: dict[str, tuple[str, ...]] = {
    "calib/audio-eq-tilt-75": ("family/audio-eq-tilt",),
    "calib/audio-stereo-expand-76": ("family/audio-stereo-expand",),
    "calib/audio-room-reverb-77": ("family/audio-room-reverb",),
    "calib/audio-chorus-flanger-compression-modulation-quiet-bed-78": (
        "family/audio-chorus-flanger-compression-modulation-quiet-bed",
    ),
    "calib/combo-cascade-audio-eq-tilt": (
        "family/cascade-all-no-edge",
        "family/audio-eq-tilt",
    ),
    "calib/combo-cascade-audio-stereo-expand": (
        "family/cascade-all-no-edge",
        "family/audio-stereo-expand",
    ),
    "calib/combo-cascade-audio-room-reverb": (
        "family/cascade-all-no-edge",
        "family/audio-room-reverb",
    ),
    "calib/combo-cascade-audio-chorus-flanger-compression-modulation-quiet-bed": (
        "family/cascade-all-no-edge",
        "family/audio-chorus-flanger-compression-modulation-quiet-bed",
    ),
}
