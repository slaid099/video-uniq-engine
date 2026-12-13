"""Deterministic parameter sets for the audio integration wave."""

from __future__ import annotations

from typing import Any

__all__ = ["AUDIO_CASES"]

AUDIO_CASES: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
    (
        "audio_pitch",
        {"audio_pitch_min": 0.9, "audio_pitch_max": 0.9},
        {"audio_pitch_min": 1.0, "audio_pitch_max": 1.0},
    ),
    (
        "audio_rate",
        {"audio_rate_min": 0.9, "audio_rate_max": 0.9},
        {"audio_rate_min": 1.0, "audio_rate_max": 1.0},
    ),
    (
        "audio_volume",
        {"audio_volume_min": 0.5, "audio_volume_max": 0.5},
        {"audio_volume_min": 1.0, "audio_volume_max": 1.0},
    ),
    (
        "audio_bass",
        {
            "audio_bass_probability_min": 1.0,
            "audio_bass_probability_max": 1.0,
            "audio_bass_min": 5.0,
            "audio_bass_max": 5.0,
        },
        {"audio_bass_probability_min": 0.0, "audio_bass_probability_max": 0.0},
    ),
    (
        "audio_midrange",
        {
            "audio_midrange_probability_min": 1.0,
            "audio_midrange_probability_max": 1.0,
            "audio_midrange_min": 3.0,
            "audio_midrange_max": 3.0,
        },
        {"audio_midrange_probability_min": 0.0, "audio_midrange_probability_max": 0.0},
    ),
    (
        "audio_treble",
        {
            "audio_treble_probability_min": 1.0,
            "audio_treble_probability_max": 1.0,
            "audio_treble_min": 5.0,
            "audio_treble_max": 5.0,
        },
        {"audio_treble_probability_min": 0.0, "audio_treble_probability_max": 0.0},
    ),
    (
        "audio_echo",
        {
            "audio_echo_probability_min": 1.0,
            "audio_echo_probability_max": 1.0,
            "audio_echo_delay_min": 60,
            "audio_echo_delay_max": 60,
            "audio_echo_decay_min": 0.05,
            "audio_echo_decay_max": 0.05,
        },
        {"audio_echo_probability_min": 0.0, "audio_echo_probability_max": 0.0},
    ),
    (
        "audio_reverb",
        {
            "audio_reverb_probability_min": 1.0,
            "audio_reverb_probability_max": 1.0,
            "audio_reverb_delay_min": 100,
            "audio_reverb_delay_max": 100,
            "audio_reverb_decay_min": 0.1,
            "audio_reverb_decay_max": 0.1,
        },
        {"audio_reverb_probability_min": 0.0, "audio_reverb_probability_max": 0.0},
    ),
    (
        "audio_noise",
        {
            "audio_noise_probability_min": 1.0,
            "audio_noise_probability_max": 1.0,
            "audio_noise_level_min": 0.03,
            "audio_noise_level_max": 0.03,
        },
        {"audio_noise_probability_min": 0.0, "audio_noise_probability_max": 0.0},
    ),
    (
        "audio_stereo_swap",
        {
            "audio_stereo_swap_enabled": True,
            "audio_stereo_swap_probability_min": 1.0,
            "audio_stereo_swap_probability_max": 1.0,
        },
        {
            "audio_stereo_swap_enabled": True,
            "audio_stereo_swap_probability_min": 0.0,
            "audio_stereo_swap_probability_max": 0.0,
        },
    ),
    (
        "audio_phaser",
        {
            "audio_phaser_probability_min": 1.0,
            "audio_phaser_probability_max": 1.0,
        },
        {"audio_phaser_probability_min": 0.0, "audio_phaser_probability_max": 0.0},
    ),
    (
        "audio_stereo_widen",
        {
            "audio_stereo_widen_probability_min": 1.0,
            "audio_stereo_widen_probability_max": 1.0,
            "audio_stereo_widen_min": 1.4,
            "audio_stereo_widen_max": 1.4,
        },
        {"audio_stereo_widen_probability_min": 0.0, "audio_stereo_widen_probability_max": 0.0},
    ),
    (
        "loudnorm",
        {
            "loudnorm_probability_min": 1.0,
            "loudnorm_probability_max": 1.0,
            "loudnorm_i_min": -14.0,
            "loudnorm_i_max": -14.0,
            "loudnorm_tp_min": -0.5,
            "loudnorm_tp_max": -0.5,
            "loudnorm_lra_min": 15.0,
            "loudnorm_lra_max": 15.0,
        },
        {"loudnorm_probability_min": 0.0, "loudnorm_probability_max": 0.0},
    ),
    (
        "audio_spectral_poison",
        {
            "audio_spectral_poison_channel_skip_min": 0.0,
            "audio_spectral_poison_channel_skip_max": 0.0,
            "audio_spectral_poison_freq_min": 18000.0,
            "audio_spectral_poison_freq_max": 18000.0,
            "audio_spectral_poison_noise_level_min": 0.015,
            "audio_spectral_poison_noise_level_max": 0.015,
        },
        {
            "audio_spectral_poison_channel_skip_min": 1.0,
            "audio_spectral_poison_channel_skip_max": 1.0,
        },
    ),
]
