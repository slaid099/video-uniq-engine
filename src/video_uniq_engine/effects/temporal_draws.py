"""Donor-compatible draws for the shared timeline and frame-ghosting streams.

The three timeline effects share one ``seed + 200`` random stream, so their
draws happen in one fixed donor order: speed, frame blend, then frame repeat.
Frame ghosting keeps the separate ``seed + 205`` namespace and runs in the
donor shufflable phase, whose order comes from ``seed + 50`` and always stays
before the merged timeline stage.
"""

from __future__ import annotations

import hashlib
import math
import random

from pydantic import BaseModel

from video_uniq_engine.effects.params import effect_rng
from video_uniq_engine.schemas.effect.timeline_models import TimelineDraw
from video_uniq_engine.schemas.effect.timeline_params import (
    FrameBlendParams,
    FrameRepeatParams,
    SpeedParams,
)

__all__ = [
    "GROUP_SKIP_CHANCE",
    "SHUFFLABLE_ORDER",
    "SHUFFLE_SEED_OFFSET",
    "TIMELINE_ORDER",
    "TimelineDraw",
    "atempo_chain",
    "draw_timeline",
    "frame_count",
    "group_applied",
    "group_roll",
    "repeat_mapping",
    "shufflable_order",
    "trimmed_frame_count",
]

TIMELINE_ORDER = ("speed", "frame_blend", "frame_repeat")
GROUP_NAME = "temporal"
GROUP_SKIP_CHANCE = 0.25
SHUFFLE_SEED_OFFSET = 50
SHUFFLABLE_ORDER = (
    "color",
    "lut3d",
    "texture",
    "frequency",
    "pixel_perturb",
    "frame_ghosting",
)
_ATEMPO_MIN = 0.5
_ATEMPO_MAX = 2.0
_FRAME_EPSILON = 1e-9


def group_roll(seed: int, name: str) -> float:
    """Return the donor per-effect skip roll for one effect or group name."""
    digest = hashlib.sha256(name.encode()).hexdigest()[:8]
    return random.Random(seed + int(digest, 16)).random()


def group_applied(seed: int, name: str) -> bool:
    """Return whether the donor effect-skip roll keeps the stage active."""
    return group_roll(seed, name) >= GROUP_SKIP_CHANCE


def shufflable_order(seed: int) -> tuple[str, ...]:
    """Return the donor shufflable-phase category order for one job seed."""
    order = list(SHUFFLABLE_ORDER)
    random.Random(seed + SHUFFLE_SEED_OFFSET).shuffle(order)
    return tuple(order)


def atempo_chain(speed: float) -> tuple[float, ...]:
    """Split one positive speed into factors the ``atempo`` filter accepts.

    Every factor stays inside ``[0.5, 2.0]`` so no sample-skipping tempo
    instance is emitted. Technical speeds such as 0.1 or 3.0 therefore keep
    their full audio stream instead of a silently clamped tail.
    """
    if not math.isfinite(speed) or speed <= 0:
        raise ValueError("speed must be finite and positive")
    factors: list[float] = []
    remaining = speed
    while remaining > _ATEMPO_MAX:
        factors.append(_ATEMPO_MAX)
        remaining /= _ATEMPO_MAX
    while remaining < _ATEMPO_MIN:
        factors.append(_ATEMPO_MIN)
        remaining /= _ATEMPO_MIN
    factors.append(remaining)
    return tuple(factors)


def frame_count(duration: float, fps: float) -> int:
    """Return the frame count of one timeline rounded to the nearest frame."""
    if duration <= 0 or fps <= 0:
        return 0
    return max(0, int(round(duration * fps)))


def trimmed_frame_count(duration: float, fps: float) -> int:
    """Return decoded frames of an input interval that ends mid-frame.

    FFmpeg keeps every frame whose timestamp is below the interval end, so a
    fractional frame boundary rounds up. An exact boundary keeps its count.
    """
    if duration <= 0 or fps <= 0:
        return 0
    return max(0, int(math.ceil(duration * fps - _FRAME_EPSILON)))


def repeat_mapping(repetitions: tuple[int, ...]) -> tuple[int, ...]:
    """Expand donor per-frame repetitions into a ``shuffleframes`` mapping."""
    mapping: list[int] = []
    for index, repeat in enumerate(repetitions):
        mapping.extend([index] * repeat)
    return tuple(mapping)


def draw_timeline(seed: int, effects: dict[str, BaseModel]) -> TimelineDraw:
    """Replay the donor temporal stream in speed, blend, repeat order.

    Draws happen for every enabled timeline effect, including one that is
    absent from the recipe, because the donor stream always had all three
    enabled by default. An absent effect therefore keeps the values of the
    present ones stable. A disabled effect consumes no draw, exactly like the
    donor config flag.
    """
    rng = effect_rng(seed, "speed")
    speed_params = _params(effects, "speed", SpeedParams)
    speed = 1.0
    if speed_params.speed_enabled:
        speed = rng.uniform(speed_params.speed_min, speed_params.speed_max)
    blend_params = _params(effects, "frame_blend", FrameBlendParams)
    blend_probability, blend_roll, blend_opacity = _draw_blend(rng, blend_params)
    repeat_params = _params(effects, "frame_repeat", FrameRepeatParams)
    repeat_probability, repeat_roll, num_frames, repetitions = _draw_repeat(rng, repeat_params)
    return TimelineDraw(
        speed=speed,
        blend_probability=blend_probability,
        blend_roll=blend_roll,
        blend_opacity=blend_opacity,
        repeat_probability=repeat_probability,
        repeat_roll=repeat_roll,
        num_frames=num_frames,
        repetitions=repetitions,
    )


def _draw_blend(
    rng: random.Random,
    params: FrameBlendParams,
) -> tuple[float, float, float | None]:
    """Draw the donor blend probability, roll and optional opacity."""
    if not params.frame_blend_enabled:
        return 0.0, 1.0, None
    probability = rng.uniform(
        params.frame_blend_probability_min,
        params.frame_blend_probability_max,
    )
    roll = rng.random()
    if roll < probability:
        opacity = rng.uniform(
            params.frame_blend_opacity_min,
            params.frame_blend_opacity_max,
        )
        return probability, roll, opacity
    return probability, roll, None


def _draw_repeat(
    rng: random.Random,
    params: FrameRepeatParams,
) -> tuple[float, float, int | None, tuple[int, ...]]:
    """Draw the donor repeat probability, roll and per-frame repetitions."""
    if not params.frame_repeat_enabled:
        return 0.0, 1.0, None, ()
    probability = rng.uniform(
        params.frame_repeat_probability_min,
        params.frame_repeat_probability_max,
    )
    roll = rng.random()
    if roll >= probability:
        return probability, roll, None, ()
    num_frames = rng.choice([2, 3, 4])
    repetitions = tuple(rng.choice([1, 1, 2]) for _ in range(num_frames))
    return probability, roll, num_frames, repetitions


def _params[T: BaseModel](effects: dict[str, BaseModel], name: str, model: type[T]) -> T:
    """Return the typed model of one effect or its donor defaults."""
    value = effects.get(name)
    return model.model_validate(value.model_dump()) if value is not None else model()
