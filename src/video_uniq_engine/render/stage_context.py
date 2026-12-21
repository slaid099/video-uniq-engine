"""Construction of one effect-planning stage context."""

from __future__ import annotations

from video_uniq_engine.effects import EffectContext
from video_uniq_engine.schemas.media.assets import OverlayAssetPool
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry

__all__ = ["build_stage_context"]


def build_stage_context(
    source: MediaInfo,
    duration: float,
    seed: int,
    strip_fps: bool,
    has_audio: bool,
    geometry: Geometry | None,
    canonical: bool,
    frames: int | None,
    fps: float | None,
    audio_duration: float | None,
    constant_frame_rate: bool,
    profile_id: str | None = None,
    overlay_pool: OverlayAssetPool | None = None,
) -> EffectContext:
    """Build the planning context of one stage from the previous geometry."""
    return EffectContext(
        profile_id=profile_id,
        overlay_pool=overlay_pool,
        source=source,
        input_duration=duration,
        seed=seed,
        strip_fps=strip_fps,
        has_audio=has_audio,
        geometry=geometry,
        canonical=canonical,
        input_frames=frames,
        input_fps=fps,
        input_audio_duration=audio_duration,
        constant_frame_rate=constant_frame_rate,
    )
