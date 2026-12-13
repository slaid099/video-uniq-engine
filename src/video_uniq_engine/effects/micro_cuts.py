"""Micro-cut pre-pass: donor jump-cut and black-flash FFmpeg graphs."""

from __future__ import annotations

import random

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.effects.plan import (
    EffectContext,
    EffectPlan,
    input_geometry,
    source_geometry,
)
from video_uniq_engine.schemas.effect.params import MicroCutsParams
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile, SolidWindow
from video_uniq_engine.schemas.result.models import Segment

__all__ = [
    "MIN_MICRO_CUTS_DURATION",
    "SEED_MICRO_CUTS",
    "build_micro_cuts_filter",
    "plan_micro_cuts",
]

SEED_MICRO_CUTS = 1150
MIN_MICRO_CUTS_DURATION = 5.0
_AUDIO_FORMAT = "aformat=sample_rates=48000:channel_layouts=stereo"
_Clip = tuple[str, str | None]


def plan_micro_cuts(context: EffectContext, params: MicroCutsParams) -> EffectPlan:
    """Plan the two-pass micro-cut pre-pass and its expected duration."""
    geometry = source_geometry(context)
    if context.input_duration < MIN_MICRO_CUTS_DURATION:
        return _skip(context, geometry)
    rng = effect_rng(context.seed, "micro_cuts")
    count = rng.randint(
        params.micro_cuts_count_min,
        max(params.micro_cuts_count_min, params.micro_cuts_count_max),
    )
    cut_duration = rng.uniform(
        params.micro_cuts_duration_min,
        params.micro_cuts_duration_max,
    )
    positions = _positions(rng, count, cut_duration, context.input_duration)
    if not positions:
        return _skip(context, geometry)
    graph, expected = build_micro_cuts_filter(
        context.input_duration,
        positions,
        cut_duration,
        width=geometry.width,
        height=geometry.height,
        fps=context.source.fps,
        has_audio=context.has_audio,
        mode=params.micro_cuts_mode,
    )
    if graph is None:
        return _skip(context, geometry)
    windows: tuple[SolidWindow, ...] = ()
    timeline: tuple[Segment, ...] | None = None
    if params.micro_cuts_mode == "black_flash":
        windows = _black_windows(context.input_duration, positions, cut_duration)
    else:
        remaining = _remaining_segments(context.input_duration, positions, cut_duration)
        if remaining:
            timeline = tuple(Segment(start=start, end=end, speed=1.0) for start, end in remaining)
    return EffectPlan(
        segments=timeline,
        filter_complex=None,
        expected_duration=expected,
        geometry=geometry,
        qc_profile=QcProfile(
            expected_geometry=geometry,
            expected_duration=expected,
            intentional_solid_windows=windows,
            frame_comparison="warn" if windows else "exact",
        ),
        prepass_filter_complex=graph,
    )


def build_micro_cuts_filter(
    video_duration: float,
    positions: list[float],
    cut_duration: float,
    *,
    width: int,
    height: int,
    fps: float,
    has_audio: bool,
    mode: str,
) -> tuple[str | None, float]:
    """Build the donor jump-cut or black-flash pre-pass graph."""
    if not positions:
        return None, video_duration
    if mode == "black_flash":
        return _black_flash_filter(
            video_duration,
            positions,
            cut_duration,
            width=width,
            height=height,
            fps=fps,
            has_audio=has_audio,
        )
    return _jump_cut_filter(
        video_duration,
        positions,
        cut_duration,
        width=width,
        height=height,
        has_audio=has_audio,
    )


def _jump_cut_filter(
    video_duration: float,
    positions: list[float],
    cut_duration: float,
    *,
    width: int,
    height: int,
    has_audio: bool,
) -> tuple[str | None, float]:
    """Remove each cut window and concatenate the remaining segments."""
    segments = _remaining_segments(video_duration, positions, cut_duration)
    if not segments:
        return None, video_duration
    clips = [
        _clip(index, start, end, width=width, height=height, has_audio=has_audio)
        for index, (start, end) in enumerate(segments)
    ]
    return _join_clips(clips, has_audio=has_audio), sum(end - start for start, end in segments)


def _black_flash_filter(
    video_duration: float,
    positions: list[float],
    cut_duration: float,
    *,
    width: int,
    height: int,
    fps: float,
    has_audio: bool,
) -> tuple[str | None, float]:
    """Insert black video and silence at every requested position."""
    segments = _split_segments(video_duration, positions)
    if not segments:
        return None, video_duration
    clips: list[_Clip] = []
    counter = 0
    for index, (start, end) in enumerate(segments):
        clips.append(_clip(counter, start, end, width=width, height=height, has_audio=has_audio))
        counter += 1
        if index < len(segments) - 1:
            clips.append(
                _black_clip(
                    counter,
                    cut_duration,
                    width=width,
                    height=height,
                    fps=fps,
                    has_audio=has_audio,
                )
            )
            counter += 1
    expected = video_duration + (len(segments) - 1) * cut_duration
    return _join_clips(clips, has_audio=has_audio), expected


def _remaining_segments(
    video_duration: float,
    positions: list[float],
    cut_duration: float,
) -> list[tuple[float, float]]:
    """Build segments outside every cut window, merging overlaps."""
    segments: list[tuple[float, float]] = []
    cursor = 0.0
    for position in positions:
        cut_end = min(position + cut_duration, video_duration)
        if position > cursor:
            segments.append((cursor, position))
        cursor = max(cursor, cut_end)
    if cursor < video_duration:
        segments.append((cursor, video_duration))
    return segments


def _split_segments(
    video_duration: float,
    positions: list[float],
) -> list[tuple[float, float]]:
    """Split the timeline at every position, dropping empty windows."""
    starts = [0.0, *positions]
    ends = [*positions, video_duration]
    return [(start, end) for start, end in zip(starts, ends, strict=False) if end - start > 0]


def _black_windows(
    video_duration: float,
    positions: list[float],
    cut_duration: float,
) -> tuple[SolidWindow, ...]:
    """Return the output-time window of every inserted black clip."""
    segments = _split_segments(video_duration, positions)
    windows: list[SolidWindow] = []
    offset = 0.0
    for index, (start, end) in enumerate(segments):
        offset += end - start
        if index == len(segments) - 1:
            break
        windows.append(SolidWindow(start=offset, end=offset + cut_duration))
        offset += cut_duration
    return tuple(windows)


def _clip(
    index: int,
    start: float,
    end: float,
    *,
    width: int,
    height: int,
    has_audio: bool,
) -> _Clip:
    """Build one trimmed, even-sized video clip and its audio counterpart."""
    video = (
        f"[0:v:0]trim=start={start:.6f}:end={end:.6f},setpts=PTS-STARTPTS,"
        f"crop={width}:{height}[v{index}]"
    )
    audio: str | None = None
    if has_audio:
        audio = (
            f"[0:a:0]atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS,"
            f"{_AUDIO_FORMAT}[a{index}]"
        )
    return video, audio


def _black_clip(
    index: int,
    cut_duration: float,
    *,
    width: int,
    height: int,
    fps: float,
    has_audio: bool,
) -> _Clip:
    """Build one black video clip and its silent audio counterpart."""
    video = f"color=c=black:s={width}x{height}:r={fps:.6f}:d={cut_duration:.6f}[v{index}]"
    audio: str | None = None
    if has_audio:
        audio = f"anullsrc=channel_layout=stereo:sample_rate=48000:d={cut_duration:.6f}[a{index}]"
    return video, audio


def _join_clips(clips: list[_Clip], *, has_audio: bool) -> str:
    """Concatenate clips into ``[vout]`` and, with audio, ``[aout]``."""
    parts = [part for clip in clips for part in clip if part is not None]
    video_labels = "".join(f"[v{index}]" for index in range(len(clips)))
    parts.append(f"{video_labels}concat=n={len(clips)}:v=1:a=0[vout]")
    if has_audio:
        audio_labels = "".join(f"[a{index}]" for index in range(len(clips)))
        parts.append(f"{audio_labels}concat=n={len(clips)}:v=0:a=1[aout]")
    return ";".join(parts)


def _positions(
    rng: random.Random,
    count: int,
    cut_duration: float,
    video_duration: float,
) -> list[float]:
    """Generate donor irregular cut positions away from both edges."""
    margin = cut_duration
    positions = [rng.uniform(margin, max(margin, video_duration - margin)) for _ in range(count)]
    positions.sort()
    return positions


def _skip(context: EffectContext, geometry: Geometry) -> EffectPlan:
    """Skip micro cuts; still normalize an odd source for later effects."""
    current = input_geometry(context)
    prepass: str | None = None
    if (geometry.width, geometry.height) != (current.width, current.height):
        prepass = f"[0:v:0]crop={geometry.width}:{geometry.height}[vout]"
        if context.has_audio:
            prepass = f"{prepass};[0:a:0]anull[aout]"
    return EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=context.input_duration,
        geometry=geometry,
        qc_profile=QcProfile(expected_geometry=geometry),
        prepass_filter_complex=prepass,
    )
