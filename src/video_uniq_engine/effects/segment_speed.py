"""Deterministic ``segment_speed`` effect: segment planning and FFmpeg graph."""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Sequence

from video_uniq_engine.effects.plan import EffectContext, EffectPlan, input_geometry
from video_uniq_engine.effects.timeline_context import stage_audio_duration, stage_frame_count
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.job.models import SegmentSpeedParams
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile
from video_uniq_engine.schemas.result.models import Segment

__all__ = ["build_filter", "build_segments", "effect_seed", "plan_segment_speed"]

_EFFECT_NAMESPACE = "segment_speed"
_MIN_SEGMENT_SECONDS = 0.05
_TEMPO_MIN = 0.5
_TEMPO_MAX = 2.0
# A 4 ms linear crossfade hides the phase jump between independent atempo
# branches without boosting the peak: the two linear gains add up to one.
_AUDIO_CROSSFADE_SECONDS = 0.004
# Read past a branch end so WSOLA tail loss never needs a silence fill while
# the source continues. 100 ms is above the measured 29 ms worst-case deficit.
_AUDIO_READ_MARGIN_SECONDS = 0.1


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
        frames = min(max(min_frames, int(round(length * fps))), remaining)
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
    graph = build_filter(
        segments,
        context.has_audio,
        strip_fps=context.strip_fps,
        audio_duration=stage_audio_duration(context),
        audio_sample_rate=context.source.audio_sample_rate,
        audio_layout=context.source.audio_channel_layout
        or ("mono" if context.source.audio_channels == 1 else "stereo"),
    )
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
            time_alignment="frame_index",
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
    audio_duration: float | None = None,
    audio_sample_rate: int | None = None,
    audio_layout: str | None = None,
) -> str:
    """Build one ``filter_complex`` graph from trim, atempo and crossfade stages.

    Args:
        segments: Frame-aligned segments in playback order.
        has_audio: Whether the source has an audio stream to process.
        strip_fps: Emit ``setpts=...:strip_fps=1`` for FFmpeg 8+.
        audio_duration: Audio length entering the stage. It bounds source
            reads, so a short track is padded only at its real EOF.
        audio_sample_rate: Sample rate used for silence branches past EOF.
        audio_layout: Channel layout used for those silence branches.

    Returns:
        A graph producing ``[vout]`` and, with audio, ``[aout]``.

    Raises:
        EngineError: When there is nothing to render.
    """
    if not segments:
        raise EngineError("invalid_effect", "segment list must not be empty")
    parts: list[str] = []
    for index, segment in enumerate(segments):
        parts.append(_video_branch(index, segment, strip_fps=strip_fps))
    video_inputs = "".join(f"[v{index}]" for index in range(len(segments)))
    parts.append(f"{video_inputs}concat=n={len(segments)}:v=1:a=0[vout]")
    if has_audio:
        parts.extend(
            _audio_graph(
                segments,
                audio_duration,
                sample_rate=audio_sample_rate,
                layout=audio_layout,
            )
        )
    return ";".join(parts)


def _audio_graph(
    segments: Sequence[Segment],
    audio_duration: float | None,
    *,
    sample_rate: int | None,
    layout: str | None,
) -> list[str]:
    """Build audio branches, crossfade the joins and pin the total duration.

    Branches read past their segment, so only a read touching the real EOF is
    padded. Bodies plus crossfade overlaps concatenate to exactly
    ``sum((end - start) / speed)``.
    """
    audio_end = max(0.0, segments[-1].end if audio_duration is None else audio_duration)
    count = len(segments)
    crossfade = _AUDIO_CROSSFADE_SECONDS if count > 1 else 0.0
    total = sum((segment.end - segment.start) / segment.speed for segment in segments)
    parts = [
        _audio_branch(
            index,
            segment,
            is_last=index == count - 1,
            audio_end=audio_end,
            crossfade=crossfade,
            sample_rate=sample_rate or 48000,
            layout=layout or "stereo",
        )
        for index, segment in enumerate(segments)
    ]
    if count == 1:
        parts.append(f"[a0]atrim=start=0:end={_seconds(total)},asetpts=PTS-STARTPTS[aout]")
        return parts
    parts.extend(_audio_splits(segments, crossfade))
    labels = ["[body0]"] + [
        label for index in range(count - 1) for label in (f"[join{index}]", f"[body{index + 1}]")
    ]
    parts.append(
        "".join(labels) + f"concat=n={len(labels)}:v=0:a=1,"
        f"atrim=start=0:end={_seconds(total)},asetpts=PTS-STARTPTS[aout]"
    )
    return parts


def _audio_splits(segments: Sequence[Segment], crossfade: float) -> list[str]:
    """Split every branch and fade/mix the overlap pieces around it."""
    parts: list[str] = []
    fade = _seconds(crossfade)
    last = len(segments) - 1
    for index, segment in enumerate(segments):
        length = (segment.end - segment.start) / segment.speed
        target = _seconds(length)
        names = (["brain"] if index == 0 else ["hrain", "brain"]) + (
            ["train"] if index < last else []
        )
        pieces = "".join(f"[{name}{index}]" for name in names)
        parts.append(f"[a{index}]asplit={len(names)}{pieces}")
        if index > 0:
            parts.append(
                f"[hrain{index}]atrim=start=0:end={fade},asetpts=PTS-STARTPTS[head{index}]"
            )
        start = "0" if index == 0 else fade
        parts.append(
            f"[brain{index}]atrim=start={start}:end={target},asetpts=PTS-STARTPTS[body{index}]"
        )
        if index < last:
            parts.append(
                f"[train{index}]atrim=start={target}:end={_seconds(length + crossfade)},"
                f"asetpts=PTS-STARTPTS[tail{index}]"
            )
    for index in range(last):
        parts.append(f"[tail{index}]afade=t=out:st=0:d={fade}:curve=tri[fo{index}]")
        parts.append(f"[head{index + 1}]afade=t=in:st=0:d={fade}:curve=tri[fi{index}]")
        parts.append(
            f"[fo{index}][fi{index}]amix=inputs=2:duration=first:"
            f"dropout_transition=0:normalize=0[join{index}]"
        )
    return parts


def _seconds(value: float) -> str:
    """Format seconds with enough precision for a deterministic graph."""
    return f"{value:.6f}"


def _video_branch(index: int, segment: Segment, *, strip_fps: bool) -> str:
    """Render one video trim/setpts branch."""
    start = _seconds(segment.start)
    end = _seconds(segment.end)
    speed = _seconds(segment.speed)
    setpts = f"setpts=(PTS-STARTPTS)/{speed}"
    if strip_fps:
        setpts = f"{setpts}:strip_fps=1"
    return f"[0:v:0]trim=start={start}:end={end},{setpts}[v{index}]"


def _audio_branch(
    index: int,
    segment: Segment,
    *,
    is_last: bool,
    audio_end: float,
    crossfade: float,
    sample_rate: int,
    layout: str,
) -> str:
    """Render one audio branch with a tail margin and an exact target trim.

    ``atempo`` can lose up to a WSOLA window at the end. Reading past the
    branch end covers that loss while the source continues, so joins never
    get silence. Only a read that reaches the real EOF is padded; a branch
    starting past the EOF becomes explicit silence, keeping ``atempo`` away
    from an empty stream.
    """
    length = (segment.end - segment.start) / segment.speed + (0.0 if is_last else crossfade)
    needed = length * segment.speed + _AUDIO_READ_MARGIN_SECONDS
    if segment.start >= audio_end - 1e-9:
        return (
            f"anullsrc=channel_layout={layout}:sample_rate={sample_rate},"
            f"atrim=start=0:end={_seconds(length)},asetpts=PTS-STARTPTS[a{index}]"
        )
    read_end = min(audio_end, segment.start + needed)
    chain = (
        f"[0:a:0]atrim=start={_seconds(segment.start)}:end={_seconds(read_end)},"
        f"asetpts=PTS-STARTPTS"
    )
    if read_end < segment.start + needed - 1e-9:
        chain += f",apad=whole_dur={_seconds(needed)}"
    tempo = _seconds(min(_TEMPO_MAX, max(_TEMPO_MIN, segment.speed)))
    chain += f",atempo={tempo},atrim=start=0:end={_seconds(length)},asetpts=PTS-STARTPTS[a{index}]"
    return chain
