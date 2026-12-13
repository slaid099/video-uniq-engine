"""Stage-input timing shared by timeline and segment effects.

Each effect sees the exact frame count, rate and audio length its stage
received. The helpers fall back to the planned duration and source rate only
when an earlier stage could not report an exact value.
"""

from __future__ import annotations

from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.effects.temporal_draws import frame_count

__all__ = ["stage_audio_duration", "stage_frame_count", "stage_frame_rate"]


def stage_frame_count(context: EffectContext, fps: float | None = None) -> int:
    """Return the exact stage-input frame count when the stage reported one."""
    if context.input_frames is not None:
        return context.input_frames
    return frame_count(context.input_duration, fps or stage_frame_rate(context))


def stage_frame_rate(context: EffectContext) -> float:
    """Return the effective frame rate entering the stage."""
    if context.input_fps is not None and context.input_fps > 0:
        return context.input_fps
    return context.source.fps


def stage_audio_duration(context: EffectContext) -> float:
    """Return the audio length entering the stage, falling back to its video."""
    if context.input_audio_duration is not None:
        return context.input_audio_duration
    return context.input_duration
