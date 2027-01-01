"""Schema tests for the typed audio parameters."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from video_uniq_engine.schemas.effect.audio_params import (
    AudioBassParams,
    AudioChorusParams,
    AudioCompressionParams,
    AudioEchoParams,
    AudioEqTiltParams,
    AudioFlangerParams,
    AudioMidrangeParams,
    AudioModulationParams,
    AudioNoiseParams,
    AudioPhaserParams,
    AudioPitchParams,
    AudioQuietBedParams,
    AudioRateParams,
    AudioReplaceParams,
    AudioReverbParams,
    AudioRoomReverbParams,
    AudioSpectralPoisonParams,
    AudioStereoExpandParams,
    AudioStereoSwapParams,
    AudioStereoWidenParams,
    AudioTimeWarpParams,
    AudioTrebleParams,
    AudioVolumeParams,
    LoudnormParams,
)


def test_always_on_and_eq_defaults_are_the_donor_ranges() -> None:
    """Pitch, rate, volume and the three EQ bands keep donor defaults."""
    pitch = AudioPitchParams()
    rate = AudioRateParams()
    volume = AudioVolumeParams()
    bass = AudioBassParams()
    midrange = AudioMidrangeParams()
    treble = AudioTrebleParams()

    assert (pitch.audio_pitch_min, pitch.audio_pitch_max) == (0.93, 1.07)
    assert (rate.audio_rate_min, rate.audio_rate_max) == (0.88, 1.12)
    assert (volume.audio_volume_min, volume.audio_volume_max) == (0.75, 1.25)
    assert (bass.audio_bass_probability_min, bass.audio_bass_probability_max) == (0.2, 0.4)
    assert (bass.audio_bass_min, bass.audio_bass_max, bass.audio_bass_frequency) == (
        -5.0,
        5.0,
        100.0,
    )
    assert (midrange.audio_midrange_min, midrange.audio_midrange_max) == (-3.0, 3.0)
    assert (midrange.audio_midrange_frequency, midrange.audio_midrange_q) == (1000.0, 1.0)
    assert (treble.audio_treble_min, treble.audio_treble_max) == (-5.0, 5.0)
    assert treble.audio_treble_frequency == 3000.0


def test_delay_noise_and_norm_defaults_are_the_donor_ranges() -> None:
    """Echo, reverb, noise, channel tools, loudnorm and spectral defaults."""
    echo = AudioEchoParams()
    reverb = AudioReverbParams()
    noise = AudioNoiseParams()
    swap = AudioStereoSwapParams()
    phaser = AudioPhaserParams()
    widen = AudioStereoWidenParams()
    norm = LoudnormParams()
    spectral = AudioSpectralPoisonParams()

    assert (echo.audio_echo_delay_min, echo.audio_echo_delay_max) == (40, 80)
    assert (echo.audio_echo_decay_min, echo.audio_echo_decay_max) == (0.02, 0.05)
    assert (echo.audio_echo_in_gain, echo.audio_echo_out_gain) == (0.5, 0.8)
    assert (reverb.audio_reverb_delay_min, reverb.audio_reverb_delay_max) == (80, 150)
    assert (reverb.audio_reverb_decay_min, reverb.audio_reverb_decay_max) == (0.05, 0.1)
    assert (reverb.audio_reverb_in_gain, reverb.audio_reverb_out_gain) == (0.8, 0.9)
    assert (noise.audio_noise_level_min, noise.audio_noise_level_max) == (0.01, 0.03)
    assert swap.audio_stereo_swap_enabled is False
    assert (swap.audio_stereo_swap_probability_min, swap.audio_stereo_swap_probability_max) == (
        0.2,
        0.4,
    )
    assert (phaser.audio_phaser_probability_min, phaser.audio_phaser_probability_max) == (0.2, 0.4)
    assert (widen.audio_stereo_widen_min, widen.audio_stereo_widen_max) == (0.6, 1.4)
    assert (norm.loudnorm_i_min, norm.loudnorm_i_max) == (-20.0, -14.0)
    assert (norm.loudnorm_tp_min, norm.loudnorm_tp_max) == (-2.0, -0.5)
    assert (norm.loudnorm_lra_min, norm.loudnorm_lra_max) == (7.0, 15.0)
    assert (norm.loudnorm_probability_min, norm.loudnorm_probability_max) == (0.85, 1.0)
    assert (spectral.audio_spectral_poison_freq_min, spectral.audio_spectral_poison_freq_max) == (
        17000.0,
        19000.0,
    )
    assert (
        spectral.audio_spectral_poison_noise_level_min,
        spectral.audio_spectral_poison_noise_level_max,
    ) == (0.001, 0.015)
    assert (
        spectral.audio_spectral_poison_channel_skip_min,
        spectral.audio_spectral_poison_channel_skip_max,
    ) == (0.2, 0.4)


def test_time_warp_defaults_are_identity_strength_and_forced_gate() -> None:
    """The new clean effect defaults to half strength and always applies."""
    params = AudioTimeWarpParams()
    assert params.audio_time_warp_enabled is True
    assert (params.audio_time_warp_probability_min, params.audio_time_warp_probability_max) == (
        1.0,
        1.0,
    )
    assert (params.audio_time_warp_strength_min, params.audio_time_warp_strength_max) == (0.5, 0.5)


def test_modulation_defaults_follow_the_natural_windows() -> None:
    """The new clean effect defaults to the middle of every natural window."""
    params = AudioModulationParams()
    assert params.audio_modulation_enabled is True
    assert (
        params.audio_modulation_probability_min,
        params.audio_modulation_probability_max,
    ) == (1.0, 1.0)
    assert (
        params.audio_modulation_channel_skip_min,
        params.audio_modulation_channel_skip_max,
    ) == (0.0, 0.0)
    assert (params.audio_modulation_depth_min, params.audio_modulation_depth_max) == (0.4, 0.4)
    assert (params.audio_modulation_rate_min, params.audio_modulation_rate_max) == (4.0, 4.0)
    assert (
        params.audio_modulation_echo_decay_min,
        params.audio_modulation_echo_decay_max,
    ) == (0.3, 0.3)
    assert (
        params.audio_modulation_reverb_room_min,
        params.audio_modulation_reverb_room_max,
    ) == (0.3, 0.3)
    assert (
        params.audio_modulation_compression_ratio_min,
        params.audio_modulation_compression_ratio_max,
    ) == (3.0, 3.0)


def test_modulation_accepts_every_natural_endpoint() -> None:
    """Depth, rate, echo, room and ratio accept both schema endpoints."""
    params = AudioModulationParams(
        audio_modulation_depth_min=0.1,
        audio_modulation_depth_max=0.7,
        audio_modulation_rate_min=0.5,
        audio_modulation_rate_max=8.0,
        audio_modulation_echo_decay_min=0.0,
        audio_modulation_echo_decay_max=0.6,
        audio_modulation_reverb_room_min=0.0,
        audio_modulation_reverb_room_max=0.7,
        audio_modulation_compression_ratio_min=2.0,
        audio_modulation_compression_ratio_max=6.0,
    )
    assert (params.audio_modulation_depth_min, params.audio_modulation_depth_max) == (0.1, 0.7)
    assert (params.audio_modulation_rate_min, params.audio_modulation_rate_max) == (0.5, 8.0)
    assert (params.audio_modulation_echo_decay_min, params.audio_modulation_echo_decay_max) == (
        0.0,
        0.6,
    )
    assert (params.audio_modulation_reverb_room_min, params.audio_modulation_reverb_room_max) == (
        0.0,
        0.7,
    )
    assert (
        params.audio_modulation_compression_ratio_min,
        params.audio_modulation_compression_ratio_max,
    ) == (2.0, 6.0)


def test_chorus_defaults_follow_the_natural_windows() -> None:
    """The clean chorus defaults to the middle of every natural window."""
    params = AudioChorusParams()
    assert params.audio_chorus_enabled is True
    assert (
        params.audio_chorus_probability_min,
        params.audio_chorus_probability_max,
    ) == (1.0, 1.0)
    assert (
        params.audio_chorus_channel_skip_min,
        params.audio_chorus_channel_skip_max,
    ) == (0.0, 0.0)
    assert (params.audio_chorus_depth_min, params.audio_chorus_depth_max) == (0.4, 0.4)
    assert (params.audio_chorus_rate_min, params.audio_chorus_rate_max) == (1.0, 1.0)
    assert (
        params.audio_chorus_delay_ms_min,
        params.audio_chorus_delay_ms_max,
    ) == (15.0, 15.0)
    assert (params.audio_chorus_mix_min, params.audio_chorus_mix_max) == (0.3, 0.3)


def test_chorus_accepts_every_natural_endpoint() -> None:
    """Depth, rate, delay and mix accept both schema endpoints."""
    params = AudioChorusParams(
        audio_chorus_depth_min=0.1,
        audio_chorus_depth_max=0.7,
        audio_chorus_rate_min=0.1,
        audio_chorus_rate_max=5.0,
        audio_chorus_delay_ms_min=5.0,
        audio_chorus_delay_ms_max=40.0,
        audio_chorus_mix_min=0.1,
        audio_chorus_mix_max=0.5,
    )
    assert (params.audio_chorus_depth_min, params.audio_chorus_depth_max) == (0.1, 0.7)
    assert (params.audio_chorus_rate_min, params.audio_chorus_rate_max) == (0.1, 5.0)
    assert (params.audio_chorus_delay_ms_min, params.audio_chorus_delay_ms_max) == (5.0, 40.0)
    assert (params.audio_chorus_mix_min, params.audio_chorus_mix_max) == (0.1, 0.5)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("audio_chorus_depth_min", 0.09),
        ("audio_chorus_depth_max", 0.71),
        ("audio_chorus_rate_min", 0.09),
        ("audio_chorus_rate_max", 5.01),
        ("audio_chorus_delay_ms_min", 4.99),
        ("audio_chorus_delay_ms_max", 40.01),
        ("audio_chorus_mix_min", 0.09),
        ("audio_chorus_mix_max", 0.51),
        ("audio_chorus_probability_min", -0.01),
        ("audio_chorus_probability_max", 1.01),
        ("audio_chorus_channel_skip_min", -0.01),
        ("audio_chorus_channel_skip_max", 1.01),
    ],
)
def test_chorus_rejects_values_outside_the_natural_windows(field: str, value: float) -> None:
    """Every chorus field stays on its documented natural interval."""
    with pytest.raises(ValidationError):
        AudioChorusParams.model_validate({field: value})


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    [
        "audio_chorus_depth_min",
        "audio_chorus_depth_max",
        "audio_chorus_rate_min",
        "audio_chorus_rate_max",
        "audio_chorus_delay_ms_min",
        "audio_chorus_delay_ms_max",
        "audio_chorus_mix_min",
        "audio_chorus_mix_max",
        "audio_chorus_probability_min",
        "audio_chorus_probability_max",
        "audio_chorus_channel_skip_min",
        "audio_chorus_channel_skip_max",
    ],
)
def test_chorus_rejects_bool_and_non_finite_values(field: str, value: object) -> None:
    """Every chorus amount and gate is a strict finite float."""
    with pytest.raises(ValidationError):
        AudioChorusParams.model_validate({field: value})


def test_flanger_defaults_follow_the_natural_windows() -> None:
    """The clean flanger defaults to the middle of every natural window."""
    params = AudioFlangerParams()
    assert params.audio_flanger_enabled is True
    assert (
        params.audio_flanger_probability_min,
        params.audio_flanger_probability_max,
    ) == (1.0, 1.0)
    assert (
        params.audio_flanger_channel_skip_min,
        params.audio_flanger_channel_skip_max,
    ) == (0.0, 0.0)
    assert (params.audio_flanger_depth_min, params.audio_flanger_depth_max) == (0.35, 0.35)
    assert (params.audio_flanger_rate_min, params.audio_flanger_rate_max) == (0.5, 0.5)
    assert (
        params.audio_flanger_delay_ms_min,
        params.audio_flanger_delay_ms_max,
    ) == (3.0, 3.0)
    assert (
        params.audio_flanger_feedback_min,
        params.audio_flanger_feedback_max,
    ) == (0.3, 0.3)
    assert (params.audio_flanger_mix_min, params.audio_flanger_mix_max) == (0.3, 0.3)


def test_flanger_accepts_every_natural_endpoint() -> None:
    """Depth, rate, delay, feedback and mix accept both schema endpoints."""
    params = AudioFlangerParams(
        audio_flanger_depth_min=0.1,
        audio_flanger_depth_max=0.7,
        audio_flanger_rate_min=0.1,
        audio_flanger_rate_max=5.0,
        audio_flanger_delay_ms_min=1.0,
        audio_flanger_delay_ms_max=10.0,
        audio_flanger_feedback_min=0.0,
        audio_flanger_feedback_max=0.7,
        audio_flanger_mix_min=0.1,
        audio_flanger_mix_max=0.5,
    )
    assert (params.audio_flanger_depth_min, params.audio_flanger_depth_max) == (0.1, 0.7)
    assert (params.audio_flanger_rate_min, params.audio_flanger_rate_max) == (0.1, 5.0)
    assert (params.audio_flanger_delay_ms_min, params.audio_flanger_delay_ms_max) == (1.0, 10.0)
    assert (params.audio_flanger_feedback_min, params.audio_flanger_feedback_max) == (0.0, 0.7)
    assert (params.audio_flanger_mix_min, params.audio_flanger_mix_max) == (0.1, 0.5)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("audio_flanger_depth_min", 0.09),
        ("audio_flanger_depth_max", 0.71),
        ("audio_flanger_rate_min", 0.09),
        ("audio_flanger_rate_max", 5.01),
        ("audio_flanger_delay_ms_min", 0.99),
        ("audio_flanger_delay_ms_max", 10.01),
        ("audio_flanger_feedback_min", -0.01),
        ("audio_flanger_feedback_max", 0.71),
        ("audio_flanger_mix_min", 0.09),
        ("audio_flanger_mix_max", 0.51),
        ("audio_flanger_probability_min", -0.01),
        ("audio_flanger_probability_max", 1.01),
        ("audio_flanger_channel_skip_min", -0.01),
        ("audio_flanger_channel_skip_max", 1.01),
    ],
)
def test_flanger_rejects_values_outside_the_natural_windows(field: str, value: float) -> None:
    """Every flanger field stays on its documented natural interval."""
    with pytest.raises(ValidationError):
        AudioFlangerParams.model_validate({field: value})


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    [
        "audio_flanger_depth_min",
        "audio_flanger_depth_max",
        "audio_flanger_rate_min",
        "audio_flanger_rate_max",
        "audio_flanger_delay_ms_min",
        "audio_flanger_delay_ms_max",
        "audio_flanger_feedback_min",
        "audio_flanger_feedback_max",
        "audio_flanger_mix_min",
        "audio_flanger_mix_max",
        "audio_flanger_probability_min",
        "audio_flanger_probability_max",
        "audio_flanger_channel_skip_min",
        "audio_flanger_channel_skip_max",
    ],
)
def test_flanger_rejects_bool_and_non_finite_values(field: str, value: object) -> None:
    """Every flanger amount and gate is a strict finite float."""
    with pytest.raises(ValidationError):
        AudioFlangerParams.model_validate({field: value})


def test_flanger_rejects_an_inverted_range() -> None:
    """A min above its paired max is rejected before planning."""
    with pytest.raises(ValidationError):
        AudioFlangerParams(
            audio_flanger_depth_min=0.6,
            audio_flanger_depth_max=0.4,
        )


def test_compression_defaults_follow_the_natural_windows() -> None:
    """The clean compressor defaults to the middle of every natural window."""
    params = AudioCompressionParams()
    assert params.audio_compression_enabled is True
    assert (
        params.audio_compression_probability_min,
        params.audio_compression_probability_max,
    ) == (1.0, 1.0)
    assert (
        params.audio_compression_channel_skip_min,
        params.audio_compression_channel_skip_max,
    ) == (0.0, 0.0)
    assert (
        params.audio_compression_threshold_db_min,
        params.audio_compression_threshold_db_max,
    ) == (-18.0, -18.0)
    assert (
        params.audio_compression_ratio_min,
        params.audio_compression_ratio_max,
    ) == (3.0, 3.0)
    assert (
        params.audio_compression_attack_ms_min,
        params.audio_compression_attack_ms_max,
    ) == (10.0, 10.0)
    assert (
        params.audio_compression_release_ms_min,
        params.audio_compression_release_ms_max,
    ) == (120.0, 120.0)
    assert (
        params.audio_compression_makeup_db_min,
        params.audio_compression_makeup_db_max,
    ) == (0.0, 0.0)


def test_compression_accepts_every_natural_endpoint() -> None:
    """Threshold, ratio, attack, release and makeup accept both endpoints."""
    params = AudioCompressionParams(
        audio_compression_threshold_db_min=-30.0,
        audio_compression_threshold_db_max=-5.0,
        audio_compression_ratio_min=1.5,
        audio_compression_ratio_max=6.0,
        audio_compression_attack_ms_min=5.0,
        audio_compression_attack_ms_max=50.0,
        audio_compression_release_ms_min=50.0,
        audio_compression_release_ms_max=400.0,
        audio_compression_makeup_db_min=0.0,
        audio_compression_makeup_db_max=6.0,
    )
    assert (
        params.audio_compression_threshold_db_min,
        params.audio_compression_threshold_db_max,
    ) == (-30.0, -5.0)
    assert (params.audio_compression_ratio_min, params.audio_compression_ratio_max) == (
        1.5,
        6.0,
    )
    assert (
        params.audio_compression_attack_ms_min,
        params.audio_compression_attack_ms_max,
    ) == (5.0, 50.0)
    assert (
        params.audio_compression_release_ms_min,
        params.audio_compression_release_ms_max,
    ) == (50.0, 400.0)
    assert (
        params.audio_compression_makeup_db_min,
        params.audio_compression_makeup_db_max,
    ) == (0.0, 6.0)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("audio_compression_threshold_db_min", -30.01),
        ("audio_compression_threshold_db_max", -4.99),
        ("audio_compression_ratio_min", 1.49),
        ("audio_compression_ratio_max", 6.01),
        ("audio_compression_attack_ms_min", 4.99),
        ("audio_compression_attack_ms_max", 50.01),
        ("audio_compression_release_ms_min", 49.99),
        ("audio_compression_release_ms_max", 400.01),
        ("audio_compression_makeup_db_min", -0.01),
        ("audio_compression_makeup_db_max", 6.01),
        ("audio_compression_probability_min", -0.01),
        ("audio_compression_probability_max", 1.01),
        ("audio_compression_channel_skip_min", -0.01),
        ("audio_compression_channel_skip_max", 1.01),
    ],
)
def test_compression_rejects_values_outside_the_natural_windows(field: str, value: float) -> None:
    """Every compression field stays on its documented natural interval."""
    with pytest.raises(ValidationError):
        AudioCompressionParams.model_validate({field: value})


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    [
        "audio_compression_threshold_db_min",
        "audio_compression_threshold_db_max",
        "audio_compression_ratio_min",
        "audio_compression_ratio_max",
        "audio_compression_attack_ms_min",
        "audio_compression_attack_ms_max",
        "audio_compression_release_ms_min",
        "audio_compression_release_ms_max",
        "audio_compression_makeup_db_min",
        "audio_compression_makeup_db_max",
        "audio_compression_probability_min",
        "audio_compression_probability_max",
        "audio_compression_channel_skip_min",
        "audio_compression_channel_skip_max",
    ],
)
def test_compression_rejects_bool_and_non_finite_values(field: str, value: object) -> None:
    """Every compression amount and gate is a strict finite float."""
    with pytest.raises(ValidationError):
        AudioCompressionParams.model_validate({field: value})


def test_compression_rejects_an_inverted_range() -> None:
    """A min above its paired max is rejected before planning."""
    with pytest.raises(ValidationError):
        AudioCompressionParams(
            audio_compression_ratio_min=5.0,
            audio_compression_ratio_max=2.0,
        )


def test_replace_defaults_and_policy() -> None:
    """Replacement defaults match the donor pre-pass and reject unsafe dirs."""
    params = AudioReplaceParams()
    assert params.audio_replace_enabled is True
    assert params.audio_replace_dir == "audio"
    assert (params.audio_replace_probability_min, params.audio_replace_probability_max) == (
        0.3,
        0.7,
    )
    assert (
        params.audio_replace_channel_skip_min,
        params.audio_replace_channel_skip_max,
    ) == (0.2, 0.4)
    assert (params.audio_replace_strength_min, params.audio_replace_strength_max) == (1.0, 1.0)
    assert params.audio_replace_required is False


@pytest.mark.parametrize(
    ("model", "field", "value"),
    [
        (AudioPitchParams, "audio_pitch_min", 0.49),
        (AudioRateParams, "audio_rate_min", 0.09),
        (AudioVolumeParams, "audio_volume_max", 3.01),
        (AudioBassParams, "audio_bass_max", 20.1),
        (AudioMidrangeParams, "audio_midrange_q", 10.1),
        (AudioEchoParams, "audio_echo_delay_max", 10001),
        (AudioEchoParams, "audio_echo_in_gain", 1.01),
        (AudioReverbParams, "audio_reverb_decay_max", 1.01),
        (AudioNoiseParams, "audio_noise_level_max", 0.11),
        (AudioStereoWidenParams, "audio_stereo_widen_max", 10.1),
        (LoudnormParams, "loudnorm_tp_min", -9.1),
        (AudioSpectralPoisonParams, "audio_spectral_poison_freq_max", 24001),
        (AudioSpectralPoisonParams, "audio_spectral_poison_noise_level_min", -0.01),
        (AudioReplaceParams, "audio_replace_strength_min", -0.01),
        (AudioReplaceParams, "audio_replace_strength_max", 1.01),
        (AudioTimeWarpParams, "audio_time_warp_strength_min", -0.01),
        (AudioTimeWarpParams, "audio_time_warp_strength_max", 1.01),
        (AudioTimeWarpParams, "audio_time_warp_probability_min", -0.01),
        (AudioTimeWarpParams, "audio_time_warp_probability_max", 1.01),
        (AudioModulationParams, "audio_modulation_depth_min", 0.09),
        (AudioModulationParams, "audio_modulation_depth_max", 0.71),
        (AudioModulationParams, "audio_modulation_rate_min", 0.49),
        (AudioModulationParams, "audio_modulation_rate_max", 8.01),
        (AudioModulationParams, "audio_modulation_echo_decay_min", -0.01),
        (AudioModulationParams, "audio_modulation_echo_decay_max", 0.61),
        (AudioModulationParams, "audio_modulation_reverb_room_min", -0.01),
        (AudioModulationParams, "audio_modulation_reverb_room_max", 0.71),
        (AudioModulationParams, "audio_modulation_compression_ratio_min", 1.99),
        (AudioModulationParams, "audio_modulation_compression_ratio_max", 6.01),
        (AudioModulationParams, "audio_modulation_probability_min", -0.01),
        (AudioModulationParams, "audio_modulation_probability_max", 1.01),
        (AudioModulationParams, "audio_modulation_channel_skip_min", -0.01),
        (AudioModulationParams, "audio_modulation_channel_skip_max", 1.01),
    ],
)
def test_technical_bounds_reject_unrepresentable_values(
    model: type[object],
    field: str,
    value: object,
) -> None:
    """Typed technical bounds reject values FFmpeg cannot represent safely."""
    with pytest.raises(ValidationError):
        model.model_validate({field: value})


@pytest.mark.parametrize(
    "model",
    [
        AudioPitchParams,
        AudioRateParams,
        AudioVolumeParams,
        AudioBassParams,
        AudioMidrangeParams,
        AudioTrebleParams,
        AudioEchoParams,
        AudioReverbParams,
        AudioNoiseParams,
        AudioStereoSwapParams,
        AudioPhaserParams,
        AudioStereoWidenParams,
        LoudnormParams,
        AudioSpectralPoisonParams,
        AudioReplaceParams,
        AudioTimeWarpParams,
        AudioModulationParams,
        AudioChorusParams,
    ],
)
def test_inverted_ranges_are_rejected(model: type[object]) -> None:
    """Every min/max pair is validated by the shared range model."""
    fields = model.model_fields
    low_field = next(name for name in fields if name.endswith("_min"))
    high_field = f"{low_field[:-4]}_max"
    with pytest.raises(ValidationError):
        model.model_validate({low_field: 1.0, high_field: 0.0})


@pytest.mark.parametrize(
    "directory",
    ["../audio", "/absolute", "audio/../../escape", "audio\\windows", ""],
)
def test_replace_directory_rejects_unsafe_paths(directory: str) -> None:
    """The asset directory must stay a safe relative POSIX path."""
    with pytest.raises(ValidationError):
        AudioReplaceParams(audio_replace_dir=directory)


def test_required_replace_cannot_be_disabled() -> None:
    """A required replacement must remain enabled."""
    with pytest.raises(ValidationError):
        AudioReplaceParams(audio_replace_required=True, audio_replace_enabled=False)


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    ["audio_replace_strength_min", "audio_replace_strength_max"],
)
def test_replace_strength_rejects_bool_and_non_finite_values(field: str, value: object) -> None:
    """Strength is a strict finite float bounded by the mix interval."""
    with pytest.raises(ValidationError):
        AudioReplaceParams.model_validate({field: value})


def test_replace_strength_rejects_an_inverted_range() -> None:
    """The explicit strength range obeys the shared min/max contract."""
    with pytest.raises(ValidationError):
        AudioReplaceParams(
            audio_replace_strength_min=0.8,
            audio_replace_strength_max=0.4,
        )


def test_replace_strength_accepts_the_closed_mix_interval() -> None:
    """Both endpoints of the documented 0.0..1.0 strength interval are valid."""
    source = AudioReplaceParams(
        audio_replace_strength_min=0.0,
        audio_replace_strength_max=1.0,
    )
    assert (source.audio_replace_strength_min, source.audio_replace_strength_max) == (0.0, 1.0)


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    ["audio_time_warp_strength_min", "audio_time_warp_strength_max"],
)
def test_time_warp_strength_rejects_bool_and_non_finite_values(
    field: str,
    value: object,
) -> None:
    """Strength is a strict finite float on the closed 0.0..1.0 interval."""
    with pytest.raises(ValidationError):
        AudioTimeWarpParams.model_validate({field: value})


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    ["audio_time_warp_probability_min", "audio_time_warp_probability_max"],
)
def test_time_warp_probability_rejects_non_finite_values(field: str, value: object) -> None:
    """The probability gate is a finite float on the closed 0.0..1.0 interval."""
    with pytest.raises(ValidationError):
        AudioTimeWarpParams.model_validate({field: value})


_MODULATION_AMOUNT_FIELDS = (
    "audio_modulation_depth_min",
    "audio_modulation_depth_max",
    "audio_modulation_rate_min",
    "audio_modulation_rate_max",
    "audio_modulation_echo_decay_min",
    "audio_modulation_echo_decay_max",
    "audio_modulation_reverb_room_min",
    "audio_modulation_reverb_room_max",
    "audio_modulation_compression_ratio_min",
    "audio_modulation_compression_ratio_max",
)


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("field", _MODULATION_AMOUNT_FIELDS)
def test_modulation_amounts_reject_bool_and_non_finite_values(
    field: str,
    value: object,
) -> None:
    """Every modulation amount is a strict finite float in its natural window."""
    with pytest.raises(ValidationError):
        AudioModulationParams.model_validate({field: value})


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    [
        "audio_modulation_probability_min",
        "audio_modulation_probability_max",
        "audio_modulation_channel_skip_min",
        "audio_modulation_channel_skip_max",
    ],
)
def test_modulation_gates_reject_bool_and_non_finite_values(field: str, value: object) -> None:
    """Both gates are strict finite floats on the closed 0.0..1.0 interval."""
    with pytest.raises(ValidationError):
        AudioModulationParams.model_validate({field: value})


def test_time_warp_strength_and_probability_accept_the_closed_interval() -> None:
    """Both endpoints of every new range are valid and stay independent."""
    params = AudioTimeWarpParams(
        audio_time_warp_strength_min=0.0,
        audio_time_warp_strength_max=1.0,
        audio_time_warp_probability_min=0.0,
        audio_time_warp_probability_max=1.0,
    )
    assert (params.audio_time_warp_strength_min, params.audio_time_warp_strength_max) == (0.0, 1.0)
    assert (params.audio_time_warp_probability_min, params.audio_time_warp_probability_max) == (
        0.0,
        1.0,
    )


def test_quiet_bed_defaults_are_a_quiet_always_on_bed() -> None:
    """The bed defaults to 17.5 percent and an always-open gate."""
    params = AudioQuietBedParams()
    assert params.audio_quiet_bed_enabled is True
    assert (
        params.audio_quiet_bed_probability_min,
        params.audio_quiet_bed_probability_max,
    ) == (1.0, 1.0)
    assert (params.audio_quiet_bed_level_min, params.audio_quiet_bed_level_max) == (
        0.175,
        0.175,
    )


def test_quiet_bed_accepts_the_closed_level_and_probability_intervals() -> None:
    """Both endpoints of 0.10..0.25 and 0.0..1.0 are valid."""
    params = AudioQuietBedParams(
        audio_quiet_bed_probability_min=0.0,
        audio_quiet_bed_probability_max=1.0,
        audio_quiet_bed_level_min=0.10,
        audio_quiet_bed_level_max=0.25,
    )
    assert (params.audio_quiet_bed_level_min, params.audio_quiet_bed_level_max) == (0.10, 0.25)


@pytest.mark.parametrize(
    ("low", "high"),
    [(0.20, 0.10), (0.10, 0.251), (0.099, 0.25)],
)
def test_quiet_bed_rejects_inverted_or_out_of_range_levels(low: float, high: float) -> None:
    """A level outside 0.10..0.25 or an inverted pair is invalid."""
    with pytest.raises(ValidationError):
        AudioQuietBedParams(
            audio_quiet_bed_level_min=low,
            audio_quiet_bed_level_max=high,
        )


@pytest.mark.parametrize(
    ("low", "high"),
    [(0.8, 0.5), (-0.1, 1.0), (0.0, 1.1)],
)
def test_quiet_bed_rejects_invalid_probability_ranges(low: float, high: float) -> None:
    """The probability gate stays on the closed 0.0..1.0 interval."""
    with pytest.raises(ValidationError):
        AudioQuietBedParams(
            audio_quiet_bed_probability_min=low,
            audio_quiet_bed_probability_max=high,
        )


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    ["audio_quiet_bed_level_min", "audio_quiet_bed_level_max"],
)
def test_quiet_bed_level_rejects_bool_and_non_finite_values(
    field: str,
    value: object,
) -> None:
    """The bed level is a strict finite float inside 0.10..0.25."""
    with pytest.raises(ValidationError):
        AudioQuietBedParams.model_validate({field: value})


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    ["audio_quiet_bed_probability_min", "audio_quiet_bed_probability_max"],
)
def test_quiet_bed_probability_rejects_bool_and_non_finite_values(
    field: str,
    value: object,
) -> None:
    """The probability gate is a strict finite float inside 0.0..1.0."""
    with pytest.raises(ValidationError):
        AudioQuietBedParams.model_validate({field: value})


def test_eq_tilt_defaults_are_identity_and_the_gates_are_open() -> None:
    """The clean tilt defaults to an exact identity with both gates open."""
    params = AudioEqTiltParams()
    assert params.audio_eq_tilt_enabled is True
    assert (
        params.audio_eq_tilt_probability_min,
        params.audio_eq_tilt_probability_max,
    ) == (1.0, 1.0)
    assert (
        params.audio_eq_tilt_channel_skip_min,
        params.audio_eq_tilt_channel_skip_max,
    ) == (0.0, 0.0)
    assert (params.audio_eq_tilt_tilt_db_min, params.audio_eq_tilt_tilt_db_max) == (0.0, 0.0)
    assert (
        params.audio_eq_tilt_pivot_hz_min,
        params.audio_eq_tilt_pivot_hz_max,
    ) == (1000.0, 1000.0)
    assert (params.audio_eq_tilt_mix_min, params.audio_eq_tilt_mix_max) == (1.0, 1.0)


def test_eq_tilt_accepts_every_natural_endpoint() -> None:
    """Tilt, pivot and mix accept both schema endpoints."""
    params = AudioEqTiltParams(
        audio_eq_tilt_tilt_db_min=-6.0,
        audio_eq_tilt_tilt_db_max=6.0,
        audio_eq_tilt_pivot_hz_min=200.0,
        audio_eq_tilt_pivot_hz_max=4000.0,
        audio_eq_tilt_mix_min=0.1,
        audio_eq_tilt_mix_max=1.0,
    )
    assert (params.audio_eq_tilt_tilt_db_min, params.audio_eq_tilt_tilt_db_max) == (-6.0, 6.0)
    assert (
        params.audio_eq_tilt_pivot_hz_min,
        params.audio_eq_tilt_pivot_hz_max,
    ) == (200.0, 4000.0)
    assert (params.audio_eq_tilt_mix_min, params.audio_eq_tilt_mix_max) == (0.1, 1.0)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("audio_eq_tilt_tilt_db_min", -6.01),
        ("audio_eq_tilt_tilt_db_max", 6.01),
        ("audio_eq_tilt_pivot_hz_min", 199.99),
        ("audio_eq_tilt_pivot_hz_max", 4000.01),
        ("audio_eq_tilt_mix_min", 0.09),
        ("audio_eq_tilt_mix_max", 1.01),
        ("audio_eq_tilt_probability_min", -0.01),
        ("audio_eq_tilt_probability_max", 1.01),
        ("audio_eq_tilt_channel_skip_min", -0.01),
        ("audio_eq_tilt_channel_skip_max", 1.01),
    ],
)
def test_eq_tilt_rejects_values_outside_the_natural_windows(field: str, value: float) -> None:
    """Every tilt field stays on its documented natural interval."""
    with pytest.raises(ValidationError):
        AudioEqTiltParams.model_validate({field: value})


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    [
        "audio_eq_tilt_tilt_db_min",
        "audio_eq_tilt_tilt_db_max",
        "audio_eq_tilt_pivot_hz_min",
        "audio_eq_tilt_pivot_hz_max",
        "audio_eq_tilt_mix_min",
        "audio_eq_tilt_mix_max",
        "audio_eq_tilt_probability_min",
        "audio_eq_tilt_probability_max",
        "audio_eq_tilt_channel_skip_min",
        "audio_eq_tilt_channel_skip_max",
    ],
)
def test_eq_tilt_rejects_bool_and_non_finite_values(field: str, value: object) -> None:
    """Every tilt amount and gate is a strict finite float."""
    with pytest.raises(ValidationError):
        AudioEqTiltParams.model_validate({field: value})


@pytest.mark.parametrize(
    ("field", "low", "high"),
    [
        ("audio_eq_tilt_tilt_db", 2.0, 1.0),
        ("audio_eq_tilt_pivot_hz", 3000.0, 1000.0),
        ("audio_eq_tilt_mix", 0.8, 0.5),
        ("audio_eq_tilt_probability", 0.8, 0.5),
    ],
)
def test_eq_tilt_rejects_inverted_ranges(field: str, low: float, high: float) -> None:
    """A min above its paired max is rejected before planning."""
    with pytest.raises(ValidationError):
        AudioEqTiltParams.model_validate({f"{field}_min": low, f"{field}_max": high})


def test_stereo_expand_defaults_are_natural_and_the_gates_are_open() -> None:
    """The clean widener defaults to a natural width with both gates open."""
    params = AudioStereoExpandParams()
    assert params.audio_stereo_expand_enabled is True
    assert (
        params.audio_stereo_expand_probability_min,
        params.audio_stereo_expand_probability_max,
    ) == (1.0, 1.0)
    assert (
        params.audio_stereo_expand_channel_skip_min,
        params.audio_stereo_expand_channel_skip_max,
    ) == (0.0, 0.0)
    assert (
        params.audio_stereo_expand_width_min,
        params.audio_stereo_expand_width_max,
    ) == (0.3, 0.3)
    assert (
        params.audio_stereo_expand_mix_min,
        params.audio_stereo_expand_mix_max,
    ) == (0.3, 0.3)


def test_stereo_expand_accepts_every_natural_endpoint() -> None:
    """Width and mix accept both schema endpoints, including the zero identity."""
    params = AudioStereoExpandParams(
        audio_stereo_expand_width_min=0.0,
        audio_stereo_expand_width_max=0.6,
        audio_stereo_expand_mix_min=0.1,
        audio_stereo_expand_mix_max=0.5,
    )
    assert (
        params.audio_stereo_expand_width_min,
        params.audio_stereo_expand_width_max,
    ) == (0.0, 0.6)
    assert (
        params.audio_stereo_expand_mix_min,
        params.audio_stereo_expand_mix_max,
    ) == (0.1, 0.5)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("audio_stereo_expand_width_min", -0.01),
        ("audio_stereo_expand_width_max", 0.61),
        ("audio_stereo_expand_mix_min", 0.09),
        ("audio_stereo_expand_mix_max", 0.51),
        ("audio_stereo_expand_probability_min", -0.01),
        ("audio_stereo_expand_probability_max", 1.01),
        ("audio_stereo_expand_channel_skip_min", -0.01),
        ("audio_stereo_expand_channel_skip_max", 1.01),
    ],
)
def test_stereo_expand_rejects_values_outside_the_natural_windows(field: str, value: float) -> None:
    """Every widener field stays on its documented natural interval."""
    with pytest.raises(ValidationError):
        AudioStereoExpandParams.model_validate({field: value})


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    [
        "audio_stereo_expand_width_min",
        "audio_stereo_expand_width_max",
        "audio_stereo_expand_mix_min",
        "audio_stereo_expand_mix_max",
        "audio_stereo_expand_probability_min",
        "audio_stereo_expand_probability_max",
        "audio_stereo_expand_channel_skip_min",
        "audio_stereo_expand_channel_skip_max",
    ],
)
def test_stereo_expand_rejects_bool_and_non_finite_values(field: str, value: object) -> None:
    """Every amount and gate is a strict finite float."""
    with pytest.raises(ValidationError):
        AudioStereoExpandParams.model_validate({field: value})


@pytest.mark.parametrize(
    ("field", "low", "high"),
    [
        ("audio_stereo_expand_width", 0.4, 0.2),
        ("audio_stereo_expand_mix", 0.4, 0.2),
        ("audio_stereo_expand_probability", 0.8, 0.5),
        ("audio_stereo_expand_channel_skip", 0.6, 0.2),
    ],
)
def test_stereo_expand_rejects_inverted_ranges(field: str, low: float, high: float) -> None:
    """A min above its paired max is rejected before planning."""
    with pytest.raises(ValidationError):
        AudioStereoExpandParams.model_validate({f"{field}_min": low, f"{field}_max": high})


def test_room_reverb_defaults_are_natural_and_the_gates_are_open() -> None:
    """The clean room reverb defaults to a natural small-room tail, gates open."""
    params = AudioRoomReverbParams()
    assert params.audio_room_reverb_enabled is True
    assert (
        params.audio_room_reverb_probability_min,
        params.audio_room_reverb_probability_max,
    ) == (1.0, 1.0)
    assert (
        params.audio_room_reverb_channel_skip_min,
        params.audio_room_reverb_channel_skip_max,
    ) == (0.0, 0.0)
    assert (
        params.audio_room_reverb_decay_min,
        params.audio_room_reverb_decay_max,
    ) == (0.3, 0.3)
    assert (
        params.audio_room_reverb_pre_delay_ms_min,
        params.audio_room_reverb_pre_delay_ms_max,
    ) == (20.0, 20.0)
    assert (
        params.audio_room_reverb_mix_min,
        params.audio_room_reverb_mix_max,
    ) == (0.25, 0.25)


def test_room_reverb_accepts_every_natural_endpoint() -> None:
    """Decay, pre-delay and mix accept both schema endpoints of their windows."""
    params = AudioRoomReverbParams(
        audio_room_reverb_decay_min=0.1,
        audio_room_reverb_decay_max=0.6,
        audio_room_reverb_pre_delay_ms_min=5.0,
        audio_room_reverb_pre_delay_ms_max=60.0,
        audio_room_reverb_mix_min=0.1,
        audio_room_reverb_mix_max=0.4,
    )
    assert (
        params.audio_room_reverb_decay_min,
        params.audio_room_reverb_decay_max,
    ) == (0.1, 0.6)
    assert (
        params.audio_room_reverb_pre_delay_ms_min,
        params.audio_room_reverb_pre_delay_ms_max,
    ) == (5.0, 60.0)
    assert (
        params.audio_room_reverb_mix_min,
        params.audio_room_reverb_mix_max,
    ) == (0.1, 0.4)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("audio_room_reverb_decay_min", 0.09),
        ("audio_room_reverb_decay_max", 0.61),
        ("audio_room_reverb_pre_delay_ms_min", 4.99),
        ("audio_room_reverb_pre_delay_ms_max", 60.01),
        ("audio_room_reverb_mix_min", 0.09),
        ("audio_room_reverb_mix_max", 0.41),
        ("audio_room_reverb_probability_min", -0.01),
        ("audio_room_reverb_probability_max", 1.01),
        ("audio_room_reverb_channel_skip_min", -0.01),
        ("audio_room_reverb_channel_skip_max", 1.01),
    ],
)
def test_room_reverb_rejects_values_outside_the_natural_windows(
    field: str,
    value: float,
) -> None:
    """Every room reverb field stays on its documented natural interval."""
    with pytest.raises(ValidationError):
        AudioRoomReverbParams.model_validate({field: value})


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "field",
    [
        "audio_room_reverb_decay_min",
        "audio_room_reverb_decay_max",
        "audio_room_reverb_pre_delay_ms_min",
        "audio_room_reverb_pre_delay_ms_max",
        "audio_room_reverb_mix_min",
        "audio_room_reverb_mix_max",
        "audio_room_reverb_probability_min",
        "audio_room_reverb_probability_max",
        "audio_room_reverb_channel_skip_min",
        "audio_room_reverb_channel_skip_max",
    ],
)
def test_room_reverb_rejects_bool_and_non_finite_values(field: str, value: object) -> None:
    """Every amount and gate is a strict finite float."""
    with pytest.raises(ValidationError):
        AudioRoomReverbParams.model_validate({field: value})


@pytest.mark.parametrize(
    ("field", "low", "high"),
    [
        ("audio_room_reverb_decay", 0.4, 0.2),
        ("audio_room_reverb_pre_delay_ms", 40.0, 10.0),
        ("audio_room_reverb_mix", 0.3, 0.15),
        ("audio_room_reverb_probability", 0.8, 0.5),
        ("audio_room_reverb_channel_skip", 0.6, 0.2),
    ],
)
def test_room_reverb_rejects_inverted_ranges(field: str, low: float, high: float) -> None:
    """A min above its paired max is rejected before planning."""
    with pytest.raises(ValidationError):
        AudioRoomReverbParams.model_validate({f"{field}_min": low, f"{field}_max": high})
