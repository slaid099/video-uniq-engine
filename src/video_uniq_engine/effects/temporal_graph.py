"""FFmpeg graph strings for one active timeline stage.

The builder reads the resolved decisions of :class:`TimelineState` and emits
the donor filter order: speed ``setpts``, blend ``tblend`` and repeat
``shuffleframes``. Audio is rewritten only when speed or repeat changes its
timeline; the graph pads and trims it to the exact video duration so a speed
factor cannot silently lose the audio tail.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from video_uniq_engine.effects.temporal_draws import atempo_chain, repeat_mapping

if TYPE_CHECKING:
    from video_uniq_engine.effects.temporal_stage import TimelineState

__all__ = ["build_stage_graph"]


def build_stage_graph(state: TimelineState) -> str | None:
    """Join the donor video chain and the optional audio timeline."""
    parts: list[str] = []
    filters = _video_filters(state)
    if filters:
        parts.append(f"[vin]{','.join(filters)}[vout]")
    audio = _audio_filter(state)
    if audio is not None:
        parts.append(audio)
    return ";".join(parts) if parts else None


def _video_filters(state: TimelineState) -> list[str]:
    """Return the donor-order video filters of an active timeline stage."""
    filters: list[str] = []
    if state.speed.applied:
        setpts = f"setpts=1/{_number(state.draws.speed)}*PTS"
        if state.context.strip_fps:
            setpts = f"{setpts}:strip_fps=1"
        filters.append(setpts)
        if state.context.constant_frame_rate:
            filters.append(f"fps={_number(state.output_fps)}")
    if state.blend.applied and state.draws.blend_opacity is not None:
        filters.append(f"tblend=all_mode=average:all_opacity={_number(state.draws.blend_opacity)}")
    if state.repeat.applied:
        filters.append(_shuffle_filter(repeat_mapping(state.draws.repetitions)))
    return filters


def _shuffle_filter(mapping: Sequence[int]) -> str:
    """Format the donor ``shuffleframes`` mapping."""
    rendered = " ".join(str(index) for index in mapping)
    return f"shuffleframes=mapping='{rendered}'"


def _audio_filter(state: TimelineState) -> str | None:
    """Build the explicit audio timeline when speed or repeat changes it."""
    if not state.context.has_audio or not (state.speed.applied or state.repeat.applied):
        return None
    parts = ["asetpts=PTS-STARTPTS"]
    if state.speed.applied:
        parts.extend(f"atempo={_number(factor)}" for factor in atempo_chain(state.draws.speed))
    parts.extend(
        [
            "apad",
            f"atrim=start=0:end={_number(state.duration)}",
            "asetpts=PTS-STARTPTS",
        ]
    )
    return f"[ain]{','.join(parts)}[aout]"


def _number(value: float) -> str:
    """Format one graph value with stable six-decimal precision."""
    return f"{value:.6f}"
