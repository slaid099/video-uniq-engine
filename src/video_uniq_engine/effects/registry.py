"""The explicit effect registry.

The registry is a plain dictionary populated by this module only. No dynamic
plugin import exists, and the render service never names a concrete effect.
Keeping the table separate from catalog composition keeps both modules within
the engine file-size limit.
"""

from __future__ import annotations

from dataclasses import replace

from video_uniq_engine.effects.audio import AUDIO_EFFECT_DEFINITIONS
from video_uniq_engine.effects.audio_replace import REPLACE_NAME, plan_audio_replace
from video_uniq_engine.effects.camera import (
    plan_camera_jitter,
    plan_rotation_wobble,
    plan_zoom_breathing,
)
from video_uniq_engine.effects.color import COLOR_EFFECT_DEFINITIONS
from video_uniq_engine.effects.composition import plan_crop_zoom, plan_vignette
from video_uniq_engine.effects.dct_perturb import plan_dct_perturb
from video_uniq_engine.effects.encoding import ENCODING_NAME, plan_encoding
from video_uniq_engine.effects.frequency import FREQUENCY_EFFECT_DEFINITIONS
from video_uniq_engine.effects.geometry import (
    plan_aspect_ratio_fill,
    plan_crop,
    plan_pad,
    plan_rotate,
)
from video_uniq_engine.effects.ghost_composite import plan_ghost_composite
from video_uniq_engine.effects.humanize import (
    plan_brightness_flicker,
    plan_gate_weave,
    plan_random_zoom_jumps,
)
from video_uniq_engine.effects.micro_cuts import plan_micro_cuts
from video_uniq_engine.effects.overlay import plan_overlay
from video_uniq_engine.effects.particles import plan_particles
from video_uniq_engine.effects.pip_composite import plan_pip_composite
from video_uniq_engine.effects.segment_speed import plan_segment_speed
from video_uniq_engine.effects.temporal import (
    FRAME_GHOSTING_DEFINITION,
    TIMELINE_EFFECT_DEFINITIONS,
)
from video_uniq_engine.effects.texture import (
    TEXTURE_EFFECT_DEFINITIONS,
    plan_pixel_perturb,
)
from video_uniq_engine.effects.time_trim import plan_time_trim
from video_uniq_engine.schemas.effect.audio_params import AudioReplaceParams
from video_uniq_engine.schemas.effect.encoding_params import EncodingParams
from video_uniq_engine.schemas.effect.models import EffectDefinition
from video_uniq_engine.schemas.effect.params import (
    AspectRatioFillParams,
    BrightnessFlickerParams,
    CameraJitterParams,
    CropParams,
    CropZoomParams,
    DctPerturbParams,
    GateWeaveParams,
    GhostCompositeParams,
    MicroCutsParams,
    OverlayParams,
    PadParams,
    ParticlesParams,
    PipCompositeParams,
    PixelPerturbParams,
    RandomZoomJumpsParams,
    RotateParams,
    RotationWobbleParams,
    VignetteParams,
    ZoomBreathingParams,
)
from video_uniq_engine.schemas.effect.timeline_params import TimeTrimParams
from video_uniq_engine.schemas.job.models import SegmentSpeedParams
from video_uniq_engine.schemas.qc.models import QcExpectations, QcThresholdOverrides

__all__ = ["EFFECT_REGISTRY"]

EFFECT_REGISTRY: dict[str, EffectDefinition] = {
    "segment_speed": EffectDefinition(
        params_model=SegmentSpeedParams,
        planner=plan_segment_speed,
    ),
    **COLOR_EFFECT_DEFINITIONS,
    **AUDIO_EFFECT_DEFINITIONS,
    REPLACE_NAME: EffectDefinition(AudioReplaceParams, plan_audio_replace),
    **TEXTURE_EFFECT_DEFINITIONS,
    **FREQUENCY_EFFECT_DEFINITIONS,
    "overlay": EffectDefinition(
        OverlayParams,
        plan_overlay,
        normalizes_geometry=True,
    ),
    "ghost_composite": EffectDefinition(
        GhostCompositeParams,
        plan_ghost_composite,
        normalizes_geometry=True,
    ),
    "pip_composite": EffectDefinition(
        PipCompositeParams,
        plan_pip_composite,
        normalizes_geometry=True,
    ),
    "pixel_perturb": EffectDefinition(PixelPerturbParams, plan_pixel_perturb),
    "particles": EffectDefinition(ParticlesParams, plan_particles),
    "dct_perturb": EffectDefinition(
        DctPerturbParams,
        plan_dct_perturb,
        normalizes_geometry=True,
    ),
    "rotate": EffectDefinition(RotateParams, plan_rotate, normalizes_geometry=True),
    "crop": EffectDefinition(CropParams, plan_crop, normalizes_geometry=True),
    "pad": EffectDefinition(PadParams, plan_pad, normalizes_geometry=True),
    "aspect_ratio_fill": EffectDefinition(
        AspectRatioFillParams,
        plan_aspect_ratio_fill,
        normalizes_geometry=True,
    ),
    "crop_zoom": EffectDefinition(CropZoomParams, plan_crop_zoom, normalizes_geometry=True),
    "vignette": EffectDefinition(VignetteParams, plan_vignette, normalizes_geometry=True),
    "zoom_breathing": EffectDefinition(
        ZoomBreathingParams,
        plan_zoom_breathing,
        normalizes_geometry=True,
    ),
    "camera_jitter": EffectDefinition(
        CameraJitterParams,
        plan_camera_jitter,
        normalizes_geometry=True,
    ),
    "rotation_wobble": EffectDefinition(
        RotationWobbleParams,
        plan_rotation_wobble,
        normalizes_geometry=True,
    ),
    "random_zoom_jumps": EffectDefinition(
        RandomZoomJumpsParams,
        plan_random_zoom_jumps,
        normalizes_geometry=True,
    ),
    "gate_weave": EffectDefinition(GateWeaveParams, plan_gate_weave, normalizes_geometry=True),
    "brightness_flicker": EffectDefinition(
        BrightnessFlickerParams,
        plan_brightness_flicker,
        normalizes_geometry=True,
    ),
    "micro_cuts": EffectDefinition(
        MicroCutsParams,
        plan_micro_cuts,
        normalizes_geometry=True,
    ),
    **TIMELINE_EFFECT_DEFINITIONS,
    "frame_ghosting": FRAME_GHOSTING_DEFINITION,
    "time_trim": EffectDefinition(TimeTrimParams, plan_time_trim),
    ENCODING_NAME: EffectDefinition(EncodingParams, plan_encoding),
}

# Effects whose own output is a declared technical behaviour. The optional
# expectation block activates the objective metric checks; every other effect
# keeps the original QC set unless a caller supplies its own QcProfile.
_EXPECTATION_OVERRIDES: dict[str, QcExpectations] = {
    "pad": QcExpectations(bars="both"),
    "vignette": QcExpectations(dark_corners=True),
    "brightness_flicker": QcExpectations(flicker=True),
    "edge_detect": QcExpectations(black_frames=True),
    # Temporal grain layers and per-pixel perturbation change luma every frame,
    # so the temporal luma-difference guard must not flag them as flicker.
    "noise_main": QcExpectations(flicker=True),
    "noise_dust": QcExpectations(flicker=True),
    "noise_grain": QcExpectations(flicker=True),
    "pixel_perturb": QcExpectations(flicker=True),
    "particles": QcExpectations(flicker=True),
}
for _name, _expectations in _EXPECTATION_OVERRIDES.items():
    _definition = EFFECT_REGISTRY[_name]
    EFFECT_REGISTRY[_name] = replace(
        _definition,
        qc_expectations=_expectations,
    )

# Calibrated per-effect source-difference thresholds derived from the objective
# sweep minima with a 15% safety margin (SSIM and PSNR), clamped to the safe
# floors in the QC schema. They keep each effect's own transform from failing
# while still rejecting corrupted output. Effects whose transform can produce a
# legitimate VMAF score near zero declare VMAF inapplicable so the check skips
# with a reason instead of relaxing the numeric floor.
_CALIBRATED_VISUAL_THRESHOLDS: dict[str, tuple[float, float, float, bool]] = {
    # name: (ssim_min, psnr_min, vmaf_min, vmaf_applicable)
    "aspect_ratio_fill": (0.52, 9.8, 1.0, False),
    "brightness": (0.65, 13.9, 42.3, True),
    "brightness_flicker": (0.73, 30.5, 81.0, True),
    "camera_jitter": (0.60, 14.7, 3.0, True),
    "colorbalance_midtones": (0.81, 22.3, 46.3, True),
    "colorbalance_shadows": (0.81, 22.3, 46.0, True),
    "contrast": (0.81, 22.8, 47.6, True),
    "crop": (0.43, 7.6, 1.0, False),
    "crop_zoom": (0.46, 8.8, 1.0, False),
    "curves": (0.78, 14.5, 23.0, True),
    "dct_perturb": (0.81, 22.3, 45.5, True),
    "dilate": (0.74, 19.4, 27.4, True),
    "edge_detect": (0.26, 6.0, 1.0, False),
    "encoding": (0.71, 21.5, 27.7, True),
    "erode": (0.73, 19.7, 24.8, True),
    "gamma": (0.81, 22.0, 40.7, True),
    "gamma_rgb": (0.62, 12.9, 46.8, True),
    "gate_weave": (0.62, 15.1, 7.1, True),
    "ghost_composite": (0.80, 21.1, 33.4, True),
    "hue_saturation": (0.80, 23.0, 42.4, True),
    "hue_shift": (0.76, 17.4, 42.3, True),
    "lut3d": (0.81, 18.5, 40.7, True),
    "micro_cuts": (0.81, 21.7, 56.4, True),
    "noise_dust": (0.45, 22.3, 42.2, True),
    "noise_grain": (0.65, 22.3, 42.1, True),
    "noise_main": (0.19, 15.5, 41.7, True),
    "overlay": (0.50, 11.0, 1.0, False),
    "pad": (0.42, 10.3, 1.0, False),
    "particles": (0.58, 16.0, 40.7, True),
    "pip_composite": (0.30, 5.6, 1.0, False),
    "pixel_perturb": (0.81, 22.3, 42.1, True),
    "random_zoom_jumps": (0.80, 19.7, 75.5, True),
    "rotate": (0.48, 11.7, 1.0, False),
    "rotation_wobble": (0.69, 17.7, 30.4, True),
    "saturation": (0.78, 20.2, 42.3, True),
    "unsharp": (0.78, 22.1, 37.3, True),
    "vignette": (0.78, 15.3, 39.9, True),
    "zoom_breathing": (0.80, 22.3, 69.1, True),
}

for _name, (_ssim, _psnr, _vmaf, _vmaf_applicable) in _CALIBRATED_VISUAL_THRESHOLDS.items():
    _definition = EFFECT_REGISTRY[_name]
    EFFECT_REGISTRY[_name] = replace(
        _definition,
        qc_thresholds=QcThresholdOverrides(
            ssim_min=_ssim,
            psnr_min=_psnr,
            vmaf_min=_vmaf,
        ),
        vmaf_applicable=_vmaf_applicable,
    )
