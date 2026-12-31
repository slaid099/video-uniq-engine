"""Approved v0.6.0 profile families.

The clean audio effects ``audio_chorus``, ``audio_flanger`` and
``audio_compression`` were shown to the user as weak/medium/strong Telegram
albums (message ids 1966, 1969 and 1972) and the strongest variant of each was
approved on 2026-12-31. The combined audio family reuses the v0.5.0 B-weak and
C-25% levers, which stay approved. The committed evidence is
``calibration/reports/v0.6.0/evidence.json``.
"""

from __future__ import annotations

from typing import Any

from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.profile.models import ProfileFamily

__all__ = ["V060_FAMILIES", "V060_PROFILE_BLUEPRINTS"]

_EVIDENCE = "calibration/reports/v0.6.0/evidence.json"


def _effect(name: str, **params: Any) -> ProfileEffect:
    return ProfileEffect(name=name, params=params)


def _v060_family(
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


# The approved strong chorus keeps the shown rate and delay and lets the
# strength pair (depth, mix) move from the engine minimum up to the album
# values only.
_AUDIO_CHORUS = _effect(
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

_AUDIO_FLANGER = _effect(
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

# The approved strong compression is the strongest setting: a more negative
# threshold, a higher ratio and more makeup gain are excluded. The range keeps
# the approved values and only weaker (higher threshold, lower ratio, slower
# attack, longer release, less makeup) settings up to the natural window.
_AUDIO_COMPRESSION = _effect(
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

V060_FAMILIES: tuple[ProfileFamily, ...] = (
    _v060_family(
        "family/audio-chorus",
        _AUDIO_CHORUS,
        description=(
            "Approved strong chorus: depth max 0.6, mix max 0.45, rate 1.0 Hz "
            "and delay 15 ms pinned to the shown strong album case."
        ),
    ),
    _v060_family(
        "family/audio-flanger",
        _AUDIO_FLANGER,
        description=(
            "Approved strong flanger: depth max 0.6, feedback max 0.5, mix max "
            "0.45, rate 0.5 Hz and delay 3 ms pinned to the shown strong case."
        ),
    ),
    _v060_family(
        "family/audio-compression",
        _AUDIO_COMPRESSION,
        description=(
            "Approved strong compression: threshold -24 dB, ratio max 5.0, "
            "attack 5 ms, release 60 ms and makeup max 4.0 dB; stronger settings "
            "are excluded and weaker ones stay inside the natural window."
        ),
    ),
    _v060_family(
        "family/audio-modulation-quiet-bed",
        _COMBINED_AUDIO_MODULATION,
        _COMBINED_AUDIO_QUIET_BED,
        description=(
            "Approved joint audio B weak plus C at the 25% mix: modulation depth "
            "0.2, rate 4.0 Hz, echo decay 0.1, reverb room 0.15, compression 2.5 "
            "and quiet bed level [0.10, 0.25]."
        ),
    ),
)

# New profiles stay pinned to explicit families: one profile per new family,
# one joint audio profile, and combined cascade profiles for every approved
# new effect and for the joint B+C family.
V060_PROFILE_BLUEPRINTS: dict[str, tuple[str, ...]] = {
    "calib/audio-chorus-71": ("family/audio-chorus",),
    "calib/audio-flanger-72": ("family/audio-flanger",),
    "calib/audio-compression-73": ("family/audio-compression",),
    "calib/audio-modulation-quiet-bed-74": ("family/audio-modulation-quiet-bed",),
    "calib/combo-cascade-audio-chorus": (
        "family/cascade-all-no-edge",
        "family/audio-chorus",
    ),
    "calib/combo-cascade-audio-flanger": (
        "family/cascade-all-no-edge",
        "family/audio-flanger",
    ),
    "calib/combo-cascade-audio-compression": (
        "family/cascade-all-no-edge",
        "family/audio-compression",
    ),
    "calib/combo-cascade-audio-modulation-quiet-bed": (
        "family/cascade-all-no-edge",
        "family/audio-modulation-quiet-bed",
    ),
}
