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
    # Near-Nyquist poison on a digital-silence track stays below the loudness
    # floor by design; silence is the declared result for that input.
    "audio_spectral_poison": QcExpectations(audio_silence=True),
}
for _name, _expectations in _EXPECTATION_OVERRIDES.items():
    _definition = EFFECT_REGISTRY[_name]
    EFFECT_REGISTRY[_name] = replace(
        _definition,
        qc_expectations=_expectations,
    )

# Effects whose declared visual transform intentionally differs from the
# source picture. The runtime guard still checks black/freeze/audio/face
# preservation; only the source-difference thresholds are relaxed explicitly.
_VISUAL_EFFECTS = frozenset(
    {
        "aspect_ratio_fill",
        "brightness",
        "brightness_flicker",
        "camera_jitter",
        "colorbalance_midtones",
        "colorbalance_shadows",
        "contrast",
        "crop",
        "crop_zoom",
        "curves",
        "dct_perturb",
        "dilate",
        "edge_detect",
        "encoding",
        "erode",
        "gamma",
        "gamma_rgb",
        "gate_weave",
        "ghost_composite",
        "hue_saturation",
        "hue_shift",
        "lut3d",
        "micro_cuts",
        "noise_dust",
        "noise_grain",
        "noise_main",
        "overlay",
        "pad",
        "particles",
        "pip_composite",
        "pixel_perturb",
        "random_zoom_jumps",
        "rotate",
        "rotation_wobble",
        "saturation",
        "unsharp",
        "vignette",
        "zoom_breathing",
    }
)
_VISUAL_THRESHOLDS = QcThresholdOverrides(
    ssim_min=0.10,
    psnr_min=2.0,
    vmaf_min=0.0,
)
for _name in _VISUAL_EFFECTS:
    _definition = EFFECT_REGISTRY[_name]
    EFFECT_REGISTRY[_name] = replace(_definition, qc_thresholds=_VISUAL_THRESHOLDS)
