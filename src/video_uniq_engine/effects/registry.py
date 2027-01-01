"""The explicit effect registry.

The registry is a plain dictionary populated by this module only. No dynamic
plugin import exists, and the render service never names a concrete effect.
Keeping the table separate from catalog composition keeps both modules within
the engine file-size limit.
"""

from __future__ import annotations

from dataclasses import replace

from video_uniq_engine.effects.audio import AUDIO_EFFECT_DEFINITIONS
from video_uniq_engine.effects.audio_chorus import EFFECT_NAME as CHORUS_NAME
from video_uniq_engine.effects.audio_chorus import plan_audio_chorus
from video_uniq_engine.effects.audio_compression import (
    EFFECT_NAME as COMPRESSION_NAME,
)
from video_uniq_engine.effects.audio_compression import plan_audio_compression
from video_uniq_engine.effects.audio_eq_tilt import EFFECT_NAME as EQ_TILT_NAME
from video_uniq_engine.effects.audio_eq_tilt import plan_audio_eq_tilt
from video_uniq_engine.effects.audio_flanger import EFFECT_NAME as FLANGER_NAME
from video_uniq_engine.effects.audio_flanger import plan_audio_flanger
from video_uniq_engine.effects.audio_modulation import (
    EFFECT_NAME as MODULATION_NAME,
)
from video_uniq_engine.effects.audio_modulation import plan_audio_modulation
from video_uniq_engine.effects.audio_quiet_bed import (
    EFFECT_NAME as QUIET_BED_NAME,
)
from video_uniq_engine.effects.audio_quiet_bed import plan_audio_quiet_bed
from video_uniq_engine.effects.audio_replace import REPLACE_NAME, plan_audio_replace
from video_uniq_engine.effects.audio_room_reverb import (
    EFFECT_NAME as ROOM_REVERB_NAME,
)
from video_uniq_engine.effects.audio_room_reverb import plan_audio_room_reverb
from video_uniq_engine.effects.audio_stereo_expand import (
    EFFECT_NAME as STEREO_EXPAND_NAME,
)
from video_uniq_engine.effects.audio_stereo_expand import plan_audio_stereo_expand
from video_uniq_engine.effects.audio_time_warp import EFFECT_NAME as TIME_WARP_NAME
from video_uniq_engine.effects.audio_time_warp import plan_audio_time_warp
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
from video_uniq_engine.schemas.effect.audio_params import (
    AudioChorusParams,
    AudioCompressionParams,
    AudioEqTiltParams,
    AudioFlangerParams,
    AudioModulationParams,
    AudioQuietBedParams,
    AudioReplaceParams,
    AudioRoomReverbParams,
    AudioStereoExpandParams,
    AudioTimeWarpParams,
)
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
from video_uniq_engine.schemas.qc.models import QcExpectations

__all__ = ["EFFECT_REGISTRY"]

EFFECT_REGISTRY: dict[str, EffectDefinition] = {
    "segment_speed": EffectDefinition(
        params_model=SegmentSpeedParams,
        planner=plan_segment_speed,
    ),
    **COLOR_EFFECT_DEFINITIONS,
    **AUDIO_EFFECT_DEFINITIONS,
    TIME_WARP_NAME: EffectDefinition(AudioTimeWarpParams, plan_audio_time_warp),
    MODULATION_NAME: EffectDefinition(AudioModulationParams, plan_audio_modulation),
    CHORUS_NAME: EffectDefinition(AudioChorusParams, plan_audio_chorus),
    FLANGER_NAME: EffectDefinition(AudioFlangerParams, plan_audio_flanger),
    COMPRESSION_NAME: EffectDefinition(AudioCompressionParams, plan_audio_compression),
    EQ_TILT_NAME: EffectDefinition(AudioEqTiltParams, plan_audio_eq_tilt),
    STEREO_EXPAND_NAME: EffectDefinition(
        AudioStereoExpandParams,
        plan_audio_stereo_expand,
    ),
    ROOM_REVERB_NAME: EffectDefinition(AudioRoomReverbParams, plan_audio_room_reverb),
    QUIET_BED_NAME: EffectDefinition(AudioQuietBedParams, plan_audio_quiet_bed),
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
