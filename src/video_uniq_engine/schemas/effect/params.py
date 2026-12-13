"""Typed parameter models for the geometry and color effect waves.

Names, defaults and donor bounds follow ``video_uniq.config``. Every model
rejects inverted ranges so a typo cannot silently produce a random range.
"""

from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, model_validator

from video_uniq_engine.schemas.effect.color_params import (
    BrightnessParams,
    ColorbalanceMidtonesParams,
    ColorbalanceShadowsParams,
    ContrastParams,
    CurvesParams,
    GammaParams,
    GammaRgbParams,
    HueSaturationParams,
    HueShiftParams,
    Lut3dParams,
    SaturationParams,
)
from video_uniq_engine.schemas.effect.compositing_params import (
    GhostCompositeParams,
    OverlayParams,
    PipCompositeParams,
)
from video_uniq_engine.schemas.effect.range import RangeModel

_RangeModel = RangeModel

__all__ = [
    "AspectRatioFillParams",
    "BrightnessFlickerParams",
    "BrightnessParams",
    "CameraJitterParams",
    "ColorbalanceMidtonesParams",
    "ColorbalanceShadowsParams",
    "ContrastParams",
    "CropParams",
    "CropZoomParams",
    "CurvesParams",
    "DctPerturbParams",
    "DilateParams",
    "EdgeDetectParams",
    "ErodeParams",
    "GammaParams",
    "GammaRgbParams",
    "GateWeaveParams",
    "GhostCompositeParams",
    "HueSaturationParams",
    "HueShiftParams",
    "Lut3dParams",
    "MicroCutsParams",
    "NoiseDustParams",
    "NoiseGrainParams",
    "NoiseMainParams",
    "OverlayParams",
    "PadParams",
    "ParticlesParams",
    "PipCompositeParams",
    "PixelPerturbParams",
    "RandomZoomJumpsParams",
    "RotateParams",
    "RotationWobbleParams",
    "SaturationParams",
    "UnsharpParams",
    "VignetteParams",
    "ZoomBreathingParams",
]


class RotateParams(RangeModel):
    """Parameters of ``rotate`` (donor degrees)."""

    rotate_min: float = Field(default=-5.0, ge=-180.0, le=180.0)
    rotate_max: float = Field(default=5.0, ge=-180.0, le=180.0)


class CropParams(RangeModel):
    """Parameters of ``crop`` (donor pixels)."""

    crop_min: int = Field(default=10, ge=0, le=100)
    crop_max: int = Field(default=50, ge=0, le=100)


class PadParams(RangeModel):
    """Parameters of ``pad`` (donor pixels)."""

    pad_min: int = Field(default=5, ge=0, le=100)
    pad_max: int = Field(default=25, ge=0, le=100)


class AspectRatioFillParams(RangeModel):
    """Parameters of ``aspect_ratio_fill``; zero targets mean no resize."""

    target_width: int = Field(default=0, ge=0)
    target_height: int = Field(default=0, ge=0)
    background_blur_sigma_min: int = Field(default=15, ge=0, le=50)
    background_blur_sigma_max: int = Field(default=35, ge=0, le=50)
    background_scale_factor_min: float = Field(default=1.1, ge=1.0, le=3.0)
    background_scale_factor_max: float = Field(default=1.5, ge=1.0, le=3.0)

    @model_validator(mode="after")
    def _validate_target(self) -> Self:
        if (self.target_width == 0) != (self.target_height == 0):
            raise ValueError("target_width and target_height must be set together")
        return self


class CropZoomParams(RangeModel):
    """Parameters of ``crop_zoom`` (donor percent)."""

    crop_zoom_min: float = Field(default=8.0, ge=0.0, le=50.0)
    crop_zoom_max: float = Field(default=18.0, ge=0.0, le=50.0)


class VignetteParams(RangeModel):
    """Parameters of ``vignette`` (donor probability and strength)."""

    vignette_probability_min: float = Field(default=0.3, ge=0.0, le=1.0)
    vignette_probability_max: float = Field(default=0.7, ge=0.0, le=1.0)
    vignette_strength_min: float = Field(default=0.3, ge=0.0, le=1.0)
    vignette_strength_max: float = Field(default=0.7, ge=0.0, le=1.0)


class ZoomBreathingParams(RangeModel):
    """Parameters of ``zoom_breathing`` (donor durations, gaps and centres)."""

    zoom_breathing_depth_min: float = Field(default=0.5, ge=0.0, le=100.0)
    zoom_breathing_depth_max: float = Field(default=2.0, ge=0.0, le=100.0)
    zoom_breathing_duration_intensity_min: float = Field(default=0.04, ge=0.0, le=1.0)
    zoom_breathing_duration_intensity_max: float = Field(default=0.10, ge=0.0, le=1.0)
    zoom_breathing_gap_intensity_min: float = Field(default=0.10, ge=0.0, le=1.0)
    zoom_breathing_gap_intensity_max: float = Field(default=0.25, ge=0.0, le=1.0)
    zoom_breathing_center_x_min: float = Field(default=-0.1, ge=-1.0, le=1.0)
    zoom_breathing_center_x_max: float = Field(default=0.1, ge=-1.0, le=1.0)
    zoom_breathing_center_y_min: float = Field(default=-0.1, ge=-1.0, le=1.0)
    zoom_breathing_center_y_max: float = Field(default=0.1, ge=-1.0, le=1.0)


class CameraJitterParams(RangeModel):
    """Parameters of ``camera_jitter`` (donor pixels, hertz and durations)."""

    camera_jitter_amplitude_min: float = Field(default=1.0, ge=0.0, le=20.0)
    camera_jitter_amplitude_max: float = Field(default=4.0, ge=0.0, le=20.0)
    camera_jitter_duration_intensity_min: float = Field(default=0.01, ge=0.0, le=1.0)
    camera_jitter_duration_intensity_max: float = Field(default=0.05, ge=0.0, le=1.0)
    camera_jitter_gap_intensity_min: float = Field(default=0.02, ge=0.0, le=1.0)
    camera_jitter_gap_intensity_max: float = Field(default=0.10, ge=0.0, le=1.0)
    camera_jitter_freq_min: float = Field(default=8.0, ge=0.1, le=100.0)
    camera_jitter_freq_max: float = Field(default=20.0, ge=0.1, le=100.0)


class RotationWobbleParams(RangeModel):
    """Parameters of ``rotation_wobble`` (donor degrees and durations)."""

    rotation_wobble_depth_min: float = Field(default=0.3, ge=0.0, le=10.0)
    rotation_wobble_depth_max: float = Field(default=0.7, ge=0.0, le=10.0)
    rotation_wobble_duration_intensity_min: float = Field(default=0.02, ge=0.0, le=1.0)
    rotation_wobble_duration_intensity_max: float = Field(default=0.07, ge=0.0, le=1.0)
    rotation_wobble_gap_intensity_min: float = Field(default=0.02, ge=0.0, le=1.0)
    rotation_wobble_gap_intensity_max: float = Field(default=0.10, ge=0.0, le=1.0)


class RandomZoomJumpsParams(RangeModel):
    """Parameters of ``random_zoom_jumps`` (donor count, factor, duration)."""

    random_zoom_jumps_count_min: int = Field(default=1, ge=1, le=10)
    random_zoom_jumps_count_max: int = Field(default=2, ge=1, le=10)
    random_zoom_jumps_factor_min: float = Field(default=1.05, ge=1.0, le=3.0)
    random_zoom_jumps_factor_max: float = Field(default=1.1, ge=1.0, le=3.0)
    random_zoom_jumps_duration_min: float = Field(default=0.2, ge=0.05, le=5.0)
    random_zoom_jumps_duration_max: float = Field(default=0.5, ge=0.05, le=5.0)


class GateWeaveParams(RangeModel):
    """Parameters of ``gate_weave`` (donor amplitude and probability)."""

    gate_weave_amplitude_min: float = Field(default=1.5, ge=0.0, le=20.0)
    gate_weave_amplitude_max: float = Field(default=2.5, ge=0.0, le=20.0)
    gate_weave_probability_min: float = Field(default=0.3, ge=0.0, le=1.0)
    gate_weave_probability_max: float = Field(default=0.5, ge=0.0, le=1.0)


class BrightnessFlickerParams(RangeModel):
    """Parameters of ``brightness_flicker`` (donor amplitude and probability)."""

    brightness_flicker_amplitude_min: float = Field(default=0.01, ge=0.0, le=0.5)
    brightness_flicker_amplitude_max: float = Field(default=0.025, ge=0.0, le=0.5)
    brightness_flicker_probability_min: float = Field(default=0.3, ge=0.0, le=1.0)
    brightness_flicker_probability_max: float = Field(default=0.5, ge=0.0, le=1.0)


class MicroCutsParams(RangeModel):
    """Parameters of ``micro_cuts``; ``jump_cut`` is the donor default mode."""

    micro_cuts_count_min: int = Field(default=1, ge=1, le=10)
    micro_cuts_count_max: int = Field(default=3, ge=1, le=10)
    micro_cuts_duration_min: float = Field(default=0.05, ge=0.01, le=2.0)
    micro_cuts_duration_max: float = Field(default=0.15, ge=0.01, le=2.0)
    micro_cuts_mode: Literal["jump_cut", "black_flash"] = "jump_cut"


class NoiseMainParams(RangeModel):
    """Parameters of ``noise_main`` (donor temporal noise)."""

    noise_main_min: int = Field(default=5, ge=0, le=100)
    noise_main_max: int = Field(default=12, ge=0, le=100)


class NoiseDustParams(RangeModel):
    """Parameters of the probabilistic ``noise_dust`` layer."""

    noise_dust_probability_min: float = Field(default=0.3, ge=0.0, le=1.0)
    noise_dust_probability_max: float = Field(default=0.7, ge=0.0, le=1.0)
    noise_dust_min: int = Field(default=5, ge=0, le=100)
    noise_dust_max: int = Field(default=15, ge=0, le=100)


class NoiseGrainParams(RangeModel):
    """Parameters of the averaged ``noise_grain`` layer."""

    noise_grain_probability_min: float = Field(default=0.3, ge=0.0, le=1.0)
    noise_grain_probability_max: float = Field(default=0.7, ge=0.0, le=1.0)
    noise_grain_min: int = Field(default=5, ge=0, le=100)
    noise_grain_max: int = Field(default=15, ge=0, le=100)


class UnsharpParams(RangeModel):
    """Parameters of ``unsharp``; a near-zero amount is an explicit no-op."""

    unsharp_min: float = Field(default=-0.7, ge=-2.0, le=2.0)
    unsharp_max: float = Field(default=1.3, ge=-2.0, le=2.0)


class PixelPerturbParams(RangeModel):
    """Parameters of ``pixel_perturb`` (per-pixel luma noise)."""

    pixel_perturb_strength_min: float = Field(default=1.0, ge=0.0, le=10.0)
    pixel_perturb_strength_max: float = Field(default=3.0, ge=0.0, le=10.0)
    pixel_perturb_probability_min: float = Field(default=0.4, ge=0.0, le=1.0)
    pixel_perturb_probability_max: float = Field(default=0.6, ge=0.0, le=1.0)


class ParticlesParams(RangeModel):
    """Parameters of the standalone default-off ``particles`` effect."""

    particles_enabled: bool = False
    particles_density_min: int = Field(default=30, ge=0, le=500)
    particles_density_max: int = Field(default=80, ge=0, le=500)
    particles_opacity_min: float = Field(default=0.3, ge=0.0, le=1.0)
    particles_opacity_max: float = Field(default=0.7, ge=0.0, le=1.0)
    particles_size_min: int = Field(default=1, ge=1, le=10)
    particles_size_max: int = Field(default=4, ge=1, le=10)
    particles_speed_min: float = Field(default=0.1, ge=0.0, le=1.0)
    particles_speed_max: float = Field(default=0.5, ge=0.0, le=1.0)


class DilateParams(RangeModel):
    """Parameters of the probabilistic ``dilate`` filter."""

    dilate_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    dilate_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    dilate_threshold_min: int = Field(default=100, ge=0, le=255)
    dilate_threshold_max: int = Field(default=200, ge=0, le=255)


class ErodeParams(RangeModel):
    """Parameters of the probabilistic ``erode`` filter."""

    erode_probability_min: float = Field(default=0.2, ge=0.0, le=1.0)
    erode_probability_max: float = Field(default=0.4, ge=0.0, le=1.0)
    erode_threshold_min: int = Field(default=100, ge=0, le=255)
    erode_threshold_max: int = Field(default=200, ge=0, le=255)


class EdgeDetectParams(RangeModel):
    """Parameters of the donor-default-off ``edge_detect`` filter."""

    edge_detect_enabled: bool = False


class DctPerturbParams(RangeModel):
    """Parameters of the DCT-domain pre-pass."""

    dct_perturb_block_size: int = Field(default=8, ge=2, le=16)
    dct_perturb_strength_min: float = Field(default=0.05, ge=0.0, le=0.3)
    dct_perturb_strength_max: float = Field(default=0.15, ge=0.0, le=0.3)
    dct_perturb_freq_threshold_min: float = Field(default=0.5, ge=0.3, le=1.0)
    dct_perturb_freq_threshold_max: float = Field(default=0.8, ge=0.3, le=1.0)
    dct_perturb_channel_skip_min: float = Field(default=0.2, ge=0.0, le=1.0)
    dct_perturb_channel_skip_max: float = Field(default=0.4, ge=0.0, le=1.0)
