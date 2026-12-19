"""Configurable output encoding: libx264 CRF/preset, AAC bitrate and faststart.

The effect adds no filter to ``filter_complex``. It resolves its ranged
parameters from the job seed and carries the exact values to the render
command and the result manifest.
"""

from __future__ import annotations

from typing import Any

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.encoding_params import EncodingParams
from video_uniq_engine.schemas.effect.models import (
    EffectContext,
    EffectPlan,
    EncodingSettings,
)
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect

__all__ = ["ENCODING_NAME", "plan_encoding"]

ENCODING_NAME = "encoding"


def plan_encoding(context: EffectContext, params: EncodingParams) -> EffectPlan:
    """Resolve the encoder ranges and record the applied settings."""
    rng = effect_rng(context.seed, ENCODING_NAME)
    crf = rng.randint(params.crf_min, params.crf_max)
    audio_bitrate = rng.randint(params.audio_bitrate_min, params.audio_bitrate_max)
    resolved: dict[str, Any] = {
        **params.model_dump(mode="json"),
        "crf": crf,
        "audio_bitrate": audio_bitrate,
    }
    entry = AppliedEffect(
        name=ENCODING_NAME,
        params=resolved,
        applied=True,
        reason=None,
    )
    return EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=context.input_duration,
        geometry=None,
        qc_profile=QcProfile(),
        applied_effects=(entry,),
        encoding=EncodingSettings(
            crf=crf,
            preset=params.preset,
            audio_bitrate=audio_bitrate,
            faststart=params.faststart,
        ),
    )
