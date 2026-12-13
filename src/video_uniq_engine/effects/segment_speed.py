"""Deterministic ``segment_speed`` effect: segment planning and FFmpeg graph."""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Sequence

from video_uniq_engine.effects.plan import EffectContext, EffectPlan, input_geometry
from video_uniq_engine.effects.timeline_context import stage_frame_count
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.job.models import SegmentSpeedParams
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["build_filter", "build_segments", "effect_seed", "plan_segment_speed"]

_EFFECT_NAMESPACE = "segment_speed"
_MIN_SEGMENT_SECONDS = 0.05
_TEMPO_MIN = 0.5
_TEMPO_MAX = 2.0


def effect_seed(seed: int) -> int:
    """Derive the effect-local RNG seed from the job seed with SHA-256."""
    digest = hashlib.sha256(f"{seed}:{_EFFECT_NAMESPACE}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def build_segments(
    duration: float,
    fps: float,
    params: SegmentSpeedParams,
    seed: int,
) -> list[Segment]:
    """Plan frame-aligned segments and their speeds for one source timeline.

    Args:
        duration: Source video duration in seconds.
        fps: Source frame rate used to align every boundary to a frame.
        params: Validated effect parameters.
        seed: Job seed; the effect derives its own RNG seed from it.

    Returns:
        Non-empty segments covering the source timeline without a short tail.

    Raises:
        EngineError: When the video is too short to contain two frames.
    """
    if duration <= 0 or fps <= 0:
        raise EngineError("invalid_video", "duration and fps must be positive")
    total_frames = int(round(duration * fps))
    if total_frames < 2:
        raise EngineError("video_too_short", "video must contain at least two frames")

    min_frames = max(2, math.ceil(_MIN_SEGMENT_SECONDS * fps))
    min_length = duration * params.intensity_min
    max_length = duration * params.intensity_max
    rng = random.Random(effect_seed(seed))

    segments: list[Segment] = []
    start_frame = 0
    while start_frame < total_frames:
        remaining = total_frames - start_frame
        length = rng.uniform(min_length, max_length)
        speed = rng.uniform(params.factor_min, params.factor_max)
        frames = max(min_frames, int(round(length * fps)))
        frames = min(frames, remaining)
        if remaining - frames < min_frames:
            frames = remaining
        end_frame = start_frame + frames
        segments.append(Segment(start=start_frame / fps, end=end_frame / fps, speed=speed))
        start_frame = end_frame
    return segments


def plan_segment_speed(context: EffectContext, params: SegmentSpeedParams) -> EffectPlan:
    """Plan frame-aligned segments, their graph and QC expectations."""
    segments = tuple(
        build_segments(context.input_duration, context.source.fps, params, context.seed)
    )
    graph = build_filter(segments, context.has_audio, strip_fps=context.strip_fps)
    graph = graph.replace("[0:v:0]", "[vin]").replace("[0:a:0]", "[ain]")
    expected = sum((segment.end - segment.start) / segment.speed for segment in segments)
    frames = stage_frame_count(context)
    current = input_geometry(context)
    geometry = Geometry(width=current.width, height=current.height)
    return EffectPlan(
        segments=segments,
        filter_complex=graph,
        expected_duration=expected,
        geometry=geometry,
        qc_profile=QcProfile(
            temporal_mapping="segment_map",
            expected_geometry=geometry,
            audio="preserve",
            expected_frame_count=frames,
            expected_fps=frames / expected if expected > 0 else None,
            expected_audio_duration=expected if context.has_audio else None,
            # A segment concat may lose one frame at a boundary; the count
            # still rejects a real drop beyond that single frame.
            frame_count_tolerance=1,
        ),
    )


def build_filter(
    segments: Sequence[Segment],
    has_audio: bool,
    *,
    strip_fps: bool = False,
) -> str:
    """Build one ``filter_complex`` graph from trim, atempo and concat stages.

    Args:
        segments: Frame-aligned segments in playback order.
        has_audio: Whether the source has an audio stream to process.
        strip_fps: Emit ``setpts=...:strip_fps=1`` for FFmpeg 8+, which
            otherwise quantizes scaled timestamps to the source frame rate.

    Returns:
        A single filter graph producing ``[vout]`` and, with audio, ``[aout]``.

    Raises:
        EngineError: When there is nothing to render.
    """
    if not segments:
        raise EngineError("invalid_effect", "segment list must not be empty")
    parts: list[str] = []
    for index, segment in enumerate(segments):
        parts.append(_video_branch(index, segment, strip_fps=strip_fps))
    if has_audio:
        for index, segment in enumerate(segments):
            parts.append(_audio_branch(index, segment))
    video_inputs = "".join(f"[v{index}]" for index in range(len(segments)))
    parts.append(f"{video_inputs}concat=n={len(segments)}:v=1:a=0[vout]")
    if has_audio:
        audio_inputs = "".join(f"[a{index}]" for index in range(len(segments)))
        parts.append(f"{audio_inputs}concat=n={len(segments)}:v=0:a=1[aout]")
    return ";".join(parts)


def _seconds(value: float) -> str:
    """Format seconds with enough precision for a deterministic graph."""
    return f"{value:.6f}"


def _tempo(speed: float) -> str:
    """Clamp a validated speed to the ``atempo`` range and format it."""
    return _seconds(min(_TEMPO_MAX, max(_TEMPO_MIN, speed)))


def _video_branch(index: int, segment: Segment, *, strip_fps: bool) -> str:
    """Render one video trim/setpts branch."""
    start = _seconds(segment.start)
    end = _seconds(segment.end)
    speed = _seconds(segment.speed)
    setpts = f"setpts=(PTS-STARTPTS)/{speed}"
    if strip_fps:
        setpts = f"{setpts}:strip_fps=1"
    return f"[0:v:0]trim=start={start}:end={end},{setpts}[v{index}]"


def _audio_branch(index: int, segment: Segment) -> str:
    """Render one audio branch and pad it to its scaled video duration.

    ``atempo`` can lose a few samples per segment; over many segments that
    accumulates into audible A/V drift. Padding and trimming every branch to
    exactly ``(end - start) / speed`` keeps the concat audio timeline aligned
    with the video timeline.
    """
    start = _seconds(segment.start)
    end = _seconds(segment.end)
    duration = _seconds((segment.end - segment.start) / segment.speed)
    return (
        f"[0:a:0]atrim=start={start}:end={end},"
        f"asetpts=PTS-STARTPTS,atempo={_tempo(segment.speed)},"
        f"apad,atrim=start=0:end={duration},asetpts=PTS-STARTPTS[a{index}]"
    )
