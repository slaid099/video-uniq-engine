"""Unit tests for the timeline wave: donor RNG, graphs and frame contracts."""

from __future__ import annotations

import math
import random
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import BaseModel

from video_uniq_engine.effects import EFFECT_REGISTRY, plan_effect
from video_uniq_engine.effects.params import effect_seed
from video_uniq_engine.effects.temporal import (
    SHUFFLABLE_ORDER,
    TIMELINE_EFFECT_MODELS,
    plan_timeline_effect,
    plan_timeline_group,
)
from video_uniq_engine.effects.temporal_draws import (
    GROUP_NAME,
    GROUP_SKIP_CHANCE,
    SHUFFLE_SEED_OFFSET,
    TIMELINE_ORDER,
    TimelineDraw,
    atempo_chain,
    draw_timeline,
    frame_count,
    group_roll,
    repeat_mapping,
    shufflable_order,
    trimmed_frame_count,
)
from video_uniq_engine.effects.temporal_stage import plan_timeline_stage
from video_uniq_engine.schemas.effect.models import EffectContext
from video_uniq_engine.schemas.effect.timeline_params import (
    FrameBlendParams,
    FrameGhostingParams,
    FrameRepeatParams,
    SpeedParams,
)
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo

_FPS = 30.0
_DURATION = 3.0
_FRAMES = 90


def _source(*, frames: int = _FRAMES, fps: float = _FPS) -> MediaInfo:
    """Build one probe result for planning."""
    duration = frames / fps
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=duration,
        width=320,
        height=240,
        fps=fps,
        nominal_fps=fps,
        video_duration=duration,
        audio_duration=duration,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        frame_count=frames,
    )


def _context(
    seed: int,
    *,
    frames: int = _FRAMES,
    fps: float = _FPS,
    duration: float | None = None,
    audio: float | None = None,
) -> EffectContext:
    """Build one stage context with exact frame and audio metadata."""
    return EffectContext(
        source=_source(frames=frames, fps=fps),
        input_duration=frames / fps if duration is None else duration,
        seed=seed,
        strip_fps=True,
        has_audio=True,
        input_frames=frames,
        input_fps=fps,
        input_audio_duration=frames / fps if audio is None else audio,
    )


def _plan(name: str, params: BaseModel, context: EffectContext):
    """Plan one registry effect with typed parameters."""
    return plan_effect(
        ProfileEffect(name=name, params=params.model_dump(mode="json")),
        context,
    )


def _find_seed(predicate) -> int:
    """Find a deterministic seed satisfying one planning predicate."""
    for seed in range(50_000):
        if predicate(seed):
            return seed
    raise AssertionError("no matching seed found")


def _group_active(seed: int) -> bool:
    """Return whether the donor group-skip roll keeps the stage active."""
    return group_roll(seed, GROUP_NAME) >= GROUP_SKIP_CHANCE


def _blend_seed(seed: int) -> bool:
    """Return whether the default stream applies frame blend."""
    return _group_active(seed) and draw_timeline(seed, {}).blend_opacity is not None


def _repeat_seed(seed: int) -> bool:
    """Return whether the default stream repeats at least one frame."""
    draw = draw_timeline(seed, {})
    return _group_active(seed) and any(repeat > 1 for repeat in draw.repetitions)


def _all_timeline_seed(seed: int) -> bool:
    """Return whether speed, blend and repeat are all active and changing."""
    draw = draw_timeline(seed, {})
    return (
        _group_active(seed)
        and not math.isclose(draw.speed, 1.0, abs_tol=1e-12)
        and draw.blend_opacity is not None
        and any(repeat > 1 for repeat in draw.repetitions)
    )


def _ghosting_seed(seed: int) -> bool:
    """Return whether ghosting is active without a channel skip."""
    return _group_active_ghosting(seed) and not _ghosting_channel_skip(seed)


def _group_active_ghosting(seed: int) -> bool:
    """Return whether the standalone ghosting group is active."""
    return group_roll(seed, "frame_ghosting") >= GROUP_SKIP_CHANCE


def _ghosting_channel_skip(seed: int) -> bool:
    """Replay the donor channel-skip roll of frame ghosting."""
    rng = random.Random(effect_seed(seed, "frame_ghosting"))
    threshold = rng.uniform(0.3, 0.5)
    return rng.random() < threshold


def _donor_default_draw(seed: int) -> TimelineDraw:
    """Replay the donor temporal stream with all three defaults enabled."""
    rng = random.Random(effect_seed(seed, "speed"))
    speed = rng.uniform(0.80, 1.20)
    blend_probability = rng.uniform(0.3, 0.7)
    blend_roll = rng.random()
    blend_opacity = rng.uniform(0.3, 0.5) if blend_roll < blend_probability else None
    repeat_probability = rng.uniform(0.2, 0.4)
    repeat_roll = rng.random()
    num_frames: int | None = None
    repetitions: tuple[int, ...] = ()
    if repeat_roll < repeat_probability:
        num_frames = rng.choice([2, 3, 4])
        repetitions = tuple(rng.choice([1, 1, 2]) for _ in range(num_frames))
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


def test_seed_offsets_match_the_donor_namespaces() -> None:
    """Speed, blend and repeat share +200; ghosting is +205."""
    assert effect_seed(7, "speed") == 207
    assert effect_seed(7, "frame_blend") == 207
    assert effect_seed(7, "frame_repeat") == 207
    assert effect_seed(7, "frame_ghosting") == 212


def test_draw_timeline_replays_the_donor_stream() -> None:
    """The shared timeline stream is drawn in speed, blend, repeat order."""
    for seed in (1, 7, 42, 1300):
        assert draw_timeline(seed, {}) == _donor_default_draw(seed)


def test_absent_effects_keep_the_donor_draw_order() -> None:
    """A repeat-only stage still consumes the speed and blend draws first."""
    seed = _find_seed(_repeat_seed)
    draw = draw_timeline(seed, {"frame_repeat": FrameRepeatParams()})

    assert draw == _donor_default_draw(seed)


def test_disabled_effect_consumes_no_draw() -> None:
    """A disabled speed flag starts the stream at the blend draw."""
    seed = 42
    draw = draw_timeline(seed, {"speed": SpeedParams(speed_enabled=False)})
    rng = random.Random(effect_seed(seed, "speed"))
    expected_probability = rng.uniform(0.3, 0.7)
    expected_roll = rng.random()

    assert draw.speed == 1.0
    assert draw.blend_probability == pytest.approx(expected_probability)
    assert draw.blend_roll == pytest.approx(expected_roll)


def test_group_skip_is_an_explicit_identity_plan() -> None:
    """A skipped group keeps the stream and records the donor roll."""
    seed = _find_seed(lambda value: group_roll(value, GROUP_NAME) < GROUP_SKIP_CHANCE)
    plan = plan_timeline_group(_context(seed), _entries())

    assert plan.expected_duration == _DURATION
    assert plan.filter_complex is None
    assert [entry.applied for entry in plan.applied_effects or ()] == [False, False, False]
    assert {entry.reason for entry in plan.applied_effects or ()} == {"group_skip"}
    assert plan.applied_effects is not None
    assert plan.applied_effects[0].params["group_skip_roll"] < GROUP_SKIP_CHANCE


def test_active_group_emits_donor_filter_order() -> None:
    """The active stage orders setpts, tblend and shuffleframes like the donor."""
    seed = _find_seed(_all_timeline_seed)
    draw = draw_timeline(seed, {})
    plan = plan_timeline_group(_context(seed), _entries())
    graph = plan.filter_complex or ""

    assert [entry.applied for entry in plan.applied_effects or ()] == [True, True, True]
    assert graph.index("setpts=") < graph.index("tblend=") < graph.index("shuffleframes=")
    assert [entry.name for entry in plan.applied_effects or ()] == list(TIMELINE_ORDER)
    mapping = repeat_mapping(draw.repetitions)
    assert plan.qc_profile.expected_frame_count == (_FRAMES - 1) // len(mapping) * len(mapping)
    assert plan.qc_profile.expected_fps == pytest.approx(_FPS * draw.speed)
    assert [timeline.drop_first for timeline in plan.qc_profile.frame_timelines] == [True]
    assert plan.qc_profile.frame_timelines[0].frame_map == repeat_mapping(draw.repetitions)


def test_speed_technical_value_builds_a_complete_audio_chain() -> None:
    """A factor of three becomes 2.0 x 1.5 and keeps the full audio timeline."""
    seed = _find_seed(_group_active)
    plan = _plan("speed", SpeedParams(speed_min=3.0, speed_max=3.0), _context(seed))
    graph = plan.filter_complex or ""

    assert plan.applied_effects is not None
    assert plan.applied_effects[0].applied is True
    assert plan.expected_duration == pytest.approx(1.0)
    assert plan.qc_profile.expected_frame_count == _FRAMES
    assert "setpts=1/3.000000*PTS:strip_fps=1" in graph
    assert "atempo=2.000000,atempo=1.500000" in graph
    assert "apad,atrim=start=0:end=1.000000,asetpts=PTS-STARTPTS" in graph
    assert plan.applied_effects[0].params["atempo_chain"] == [2.0, 1.5]


def test_speed_snaps_the_output_to_a_constant_rate() -> None:
    """A CFR speed stage emits the planned rate so the last frame survives MP4."""
    entries = (("speed", SpeedParams()),)
    cfr = plan_timeline_stage(
        _context(42),
        entries,
        _draw(speed=2.0),
        roll=1.0,
    )
    vfr = plan_timeline_stage(
        replace(_context(42), constant_frame_rate=False),
        entries,
        _draw(speed=2.0),
        roll=1.0,
    )

    assert "setpts=1/2.000000*PTS:strip_fps=1,fps=60.000000" in (cfr.filter_complex or "")
    assert "fps=" not in (vfr.filter_complex or "").replace("strip_fps=1", "")


def test_speed_identity_is_an_explicit_no_change_skip() -> None:
    """An identity draw cannot claim a temporal change."""
    seed = _find_seed(_group_active)
    plan = _plan("speed", SpeedParams(speed_min=1.0, speed_max=1.0), _context(seed))

    assert plan.filter_complex is None
    assert plan.expected_duration == _DURATION
    assert plan.applied_effects is not None
    assert plan.applied_effects[0].applied is False
    assert plan.applied_effects[0].reason == "no_change"
    assert plan.qc_profile.frame_timelines == ()


def _draw(
    *,
    blend_opacity: float | None = None,
    repetitions: tuple[int, ...] = (),
    speed: float = 1.0,
) -> TimelineDraw:
    """Build one isolated timeline draw for a single-effect stage."""
    return TimelineDraw(
        speed=speed,
        blend_probability=1.0 if blend_opacity is not None else 0.0,
        blend_roll=0.0,
        blend_opacity=blend_opacity,
        repeat_probability=1.0 if repetitions else 0.0,
        repeat_roll=0.0,
        num_frames=len(repetitions) if repetitions else None,
        repetitions=repetitions,
    )


def _repeat(
    frames: int,
    repetitions: tuple[int, ...],
    *,
    seed: int = 42,
):
    """Plan a repeat-only timeline stage over an exact frame count."""
    entries = (("frame_repeat", FrameRepeatParams()),)
    return plan_timeline_stage(
        _context(seed, frames=frames),
        entries,
        _draw(repetitions=repetitions),
        roll=1.0,
    )


def test_blend_drops_the_first_frame_and_shortens_the_plan() -> None:
    """``tblend`` has N-1 output frames and D-1/fps duration."""
    entries = (("frame_blend", FrameBlendParams()),)
    plan = plan_timeline_stage(
        _context(42),
        entries,
        _draw(blend_opacity=0.4),
        roll=1.0,
    )

    assert plan.applied_effects is not None
    assert plan.applied_effects[0].applied is True
    assert plan.qc_profile.expected_frame_count == _FRAMES - 1
    assert plan.qc_profile.expected_duration == pytest.approx((_FRAMES - 1) / _FPS)
    assert plan.qc_profile.expected_fps == _FPS
    assert plan.qc_profile.expected_audio_duration == _DURATION
    assert "tblend=all_mode=average:all_opacity=0.400000" in (plan.filter_complex or "")
    assert plan.qc_profile.frame_timelines[0].drop_first is True


def test_blend_on_one_frame_is_an_explicit_skip() -> None:
    """A single frame cannot be blended with a previous frame."""
    entries = (("frame_blend", FrameBlendParams()),)
    plan = plan_timeline_stage(
        _context(42, frames=1),
        entries,
        _draw(blend_opacity=0.4),
        roll=1.0,
    )

    assert plan.filter_complex is None
    assert plan.applied_effects is not None
    assert plan.applied_effects[0].reason == "insufficient_frames"
    assert plan.qc_profile.expected_frame_count == 1


def test_blend_on_two_frames_leaves_one_output_frame() -> None:
    """Two frames are enough for one blended frame, never an empty stream."""
    entries = (("frame_blend", FrameBlendParams()),)
    plan = plan_timeline_stage(
        _context(42, frames=2),
        entries,
        _draw(blend_opacity=0.4),
        roll=1.0,
    )

    assert plan.applied_effects is not None
    assert plan.applied_effects[0].applied is True
    assert plan.qc_profile.expected_frame_count == 1
    assert plan.qc_profile.expected_duration == pytest.approx(1 / _FPS)


def test_repeat_uses_floor_blocks_and_trims_audio_to_video() -> None:
    """Repeat keeps whole blocks and shortens both video and audio."""
    repetitions = (1, 2, 1)
    mapping = repeat_mapping(repetitions)
    plan = _repeat(10, repetitions)
    expected_frames = (10 // len(mapping)) * len(mapping)
    graph = plan.filter_complex or ""

    assert plan.applied_effects is not None
    assert plan.applied_effects[0].applied is True
    assert plan.qc_profile.expected_frame_count == expected_frames
    assert plan.qc_profile.expected_duration == pytest.approx(expected_frames / _FPS)
    assert plan.qc_profile.expected_audio_duration == pytest.approx(expected_frames / _FPS)
    assert f"shuffleframes=mapping='{_mapping_text(mapping)}'" in graph
    assert plan.qc_profile.frame_timelines[0].block == len(mapping)
    assert plan.qc_profile.frame_timelines[0].frame_map == mapping


def test_repeat_skips_when_input_is_shorter_than_the_block() -> None:
    """N < L is an explicit skip, never an empty output stream."""
    repetitions = (1, 2, 1)
    block = len(repeat_mapping(repetitions))
    plan = _repeat(block - 1, repetitions)

    assert plan.filter_complex is None
    assert plan.applied_effects is not None
    assert plan.applied_effects[0].reason == "insufficient_frames"
    assert plan.qc_profile.expected_frame_count == block - 1


def test_repeat_exact_block_and_partial_second_block() -> None:
    """N=L keeps one block and N=L+1 drops the incomplete block."""
    repetitions = (1, 2, 1)
    block = len(repeat_mapping(repetitions))

    exact = _repeat(block, repetitions)
    partial = _repeat(block + 1, repetitions)

    assert exact.qc_profile.expected_frame_count == block
    assert partial.qc_profile.expected_frame_count == block


def test_repeat_all_ones_is_no_change() -> None:
    """A mapping without a repeated frame cannot claim a temporal change."""
    draw = TimelineDraw(
        speed=1.0,
        blend_probability=0.0,
        blend_roll=1.0,
        blend_opacity=None,
        repeat_probability=1.0,
        repeat_roll=0.0,
        num_frames=2,
        repetitions=(1, 1),
    )
    entries = (("frame_repeat", FrameRepeatParams()),)
    plan = plan_timeline_stage(_context(42), entries, draw, roll=1.0)

    assert plan.filter_complex is None
    assert plan.applied_effects is not None
    assert plan.applied_effects[0].reason == "no_change"
    assert plan.qc_profile.expected_frame_count == _FRAMES


def test_blend_then_repeat_composes_floor_blocks() -> None:
    """The stage plans N-1 blended frames through whole repeat blocks."""
    draw = TimelineDraw(
        speed=1.0,
        blend_probability=1.0,
        blend_roll=0.0,
        blend_opacity=0.4,
        repeat_probability=1.0,
        repeat_roll=0.0,
        num_frames=3,
        repetitions=(1, 2, 1),
    )
    entries = (("frame_blend", FrameBlendParams()), ("frame_repeat", FrameRepeatParams()))
    plan = plan_timeline_stage(_context(42, frames=10), entries, draw, roll=1.0)

    assert plan.qc_profile.expected_frame_count == 8
    assert plan.qc_profile.expected_duration == pytest.approx(8 / _FPS)
    assert plan.qc_profile.frame_timelines[0].drop_first is True
    assert plan.qc_profile.frame_timelines[0].block == 4


def test_frame_ghosting_plan_drops_the_first_frame() -> None:
    """Ghosting is an active tblend with its own opacity and frame map."""
    seed = _find_seed(_ghosting_seed)
    plan = _plan("frame_ghosting", FrameGhostingParams(), _context(seed))

    assert plan.applied_effects is not None
    assert plan.applied_effects[0].applied is True
    assert plan.qc_profile.expected_frame_count == _FRAMES - 1
    assert plan.qc_profile.expected_duration == pytest.approx((_FRAMES - 1) / _FPS)
    assert plan.qc_profile.expected_audio_duration == _DURATION
    assert "tblend=all_mode=average:all_opacity=" in (plan.filter_complex or "")
    assert 0.05 <= plan.applied_effects[0].params["opacity"] <= 0.15


def test_frame_ghosting_channel_skip_is_recorded() -> None:
    """A channel skip carries its threshold and roll without a graph."""
    seed = _find_seed(lambda value: _group_active_ghosting(value) and _ghosting_channel_skip(value))
    plan = _plan("frame_ghosting", FrameGhostingParams(), _context(seed))

    assert plan.filter_complex is None
    assert plan.applied_effects is not None
    assert plan.applied_effects[0].reason == "channel_skip"
    assert plan.applied_effects[0].params["channel_skip"] is True
    assert 0.3 <= plan.applied_effects[0].params["channel_skip_threshold"] <= 0.5


def test_frame_ghosting_group_skip_is_recorded() -> None:
    """The standalone ghosting group has its own donor skip roll."""
    seed = _find_seed(lambda value: group_roll(value, "frame_ghosting") < GROUP_SKIP_CHANCE)
    plan = _plan("frame_ghosting", FrameGhostingParams(), _context(seed))

    assert plan.filter_complex is None
    assert plan.applied_effects is not None
    assert plan.applied_effects[0].reason == "group_skip"


def test_frame_ghosting_on_one_frame_is_an_explicit_skip() -> None:
    """One frame cannot produce a ghost trail."""
    seed = _find_seed(_ghosting_seed)
    plan = _plan("frame_ghosting", FrameGhostingParams(), _context(seed, frames=1))

    assert plan.applied_effects is not None
    assert plan.applied_effects[0].reason == "insufficient_frames"
    assert plan.qc_profile.expected_frame_count == 1


def test_frame_ghosting_uses_the_incoming_frame_rate() -> None:
    """After a speed stage ghosting keeps the scaled rate and duration."""
    seed = _find_seed(_ghosting_seed)
    context = _context(seed, duration=_FRAMES / (2 * _FPS), fps=2 * _FPS)
    plan = _plan("frame_ghosting", FrameGhostingParams(), context)

    assert plan.qc_profile.expected_fps == pytest.approx(2 * _FPS)
    assert plan.qc_profile.expected_frame_count == _FRAMES - 1
    assert plan.qc_profile.expected_duration == pytest.approx((_FRAMES - 1) / (2 * _FPS))


def test_skipped_ghosting_keeps_the_incoming_speed_timeline() -> None:
    """A 2x speed stage leaves its rate, count, duration and audio for a skip."""
    seed = _find_seed(lambda value: group_roll(value, "frame_ghosting") < GROUP_SKIP_CHANCE)
    context = EffectContext(
        source=_source(frames=_FRAMES, fps=_FPS),
        input_duration=_FRAMES / (2 * _FPS),
        seed=seed,
        strip_fps=True,
        has_audio=True,
        input_frames=_FRAMES,
        input_fps=2 * _FPS,
        input_audio_duration=_FRAMES / (2 * _FPS),
    )
    plan = _plan("frame_ghosting", FrameGhostingParams(), context)

    assert plan.applied_effects is not None
    assert plan.applied_effects[0].applied is False
    assert plan.applied_effects[0].reason == "group_skip"
    assert plan.qc_profile.expected_fps == pytest.approx(2 * _FPS)
    assert plan.qc_profile.expected_frame_count == _FRAMES
    assert plan.qc_profile.expected_duration == pytest.approx(_FRAMES / (2 * _FPS))
    assert plan.qc_profile.expected_audio_duration == pytest.approx(_FRAMES / (2 * _FPS))


def test_shufflable_order_uses_seed_plus_fifty() -> None:
    """The shufflable phase replays the donor shuffle without touching seeds."""
    for seed in (3, 42, 999):
        expected = list(SHUFFLABLE_ORDER)
        random.Random(seed + SHUFFLE_SEED_OFFSET).shuffle(expected)
        assert shufflable_order(seed) == tuple(expected)


def test_atempo_chain_covers_technical_speeds() -> None:
    """Every factor stays inside atempo's safe range and keeps the product."""
    for speed in (0.1, 0.5, 0.8, 1.0, 1.2, 2.0, 3.0):
        factors = atempo_chain(speed)
        assert math.prod(factors) == pytest.approx(speed)
        assert all(0.5 <= factor <= 2.0 for factor in factors)
    assert atempo_chain(3.0) == (2.0, 1.5)
    assert atempo_chain(1.0) == (1.0,)


@pytest.mark.parametrize("speed", [0.0, -1.0, math.inf, math.nan])
def test_atempo_chain_rejects_invalid_speeds(speed: float) -> None:
    """A non-finite or non-positive factor cannot build an audio graph."""
    with pytest.raises(ValueError):
        atempo_chain(speed)


def test_repeat_mapping_matches_donor_rules() -> None:
    """Per-frame repetitions expand to a contiguous shuffle mapping."""
    assert repeat_mapping((1, 2, 1)) == (0, 1, 1, 2)
    assert repeat_mapping((2, 2)) == (0, 0, 1, 1)
    assert repeat_mapping(()) == ()


def test_frame_count_rounds_to_the_nearest_frame() -> None:
    """Timeline lengths use the donor rounding rule."""
    assert frame_count(3.0, 30.0) == 90
    assert frame_count(0.2, 30.0) == 6
    assert frame_count(0.0, 30.0) == 0
    assert frame_count(-1.0, 30.0) == 0


def test_trimmed_frame_count_rounds_fractional_boundaries_up() -> None:
    """An input interval keeps every frame whose timestamp is below its end."""
    assert trimmed_frame_count(2.25, 30.0) == 68
    assert trimmed_frame_count(2.0, 30.0) == 60
    assert trimmed_frame_count(2.291084, 30.0) == 69
    assert trimmed_frame_count(0.0, 30.0) == 0
    assert trimmed_frame_count(1.0, 0.0) == 0


def test_registry_wires_the_timeline_group_and_standalone_ghosting() -> None:
    """The five names are registered once with the correct stage groups."""
    for name in ("speed", "frame_blend", "frame_repeat"):
        assert EFFECT_REGISTRY[name].group == "timeline"
        assert EFFECT_REGISTRY[name].params_model is TIMELINE_EFFECT_MODELS[name]
    assert EFFECT_REGISTRY["frame_ghosting"].group is None
    assert EFFECT_REGISTRY["time_trim"].group is None


def test_timeline_planner_rejects_foreign_parameters() -> None:
    """The shared planner cannot be called with another wave's model."""
    with pytest.raises(Exception, match="unknown timeline parameters"):
        plan_timeline_effect(_context(42), FrameGhostingParams())


def _entries() -> tuple[tuple[str, BaseModel], ...]:
    """Build one timeline group with all three effects enabled."""
    return (
        ("speed", SpeedParams()),
        ("frame_blend", FrameBlendParams()),
        ("frame_repeat", FrameRepeatParams()),
    )


def _mapping_text(mapping: tuple[int, ...]) -> str:
    """Render the donor shuffle mapping exactly as the graph does."""
    return " ".join(str(index) for index in mapping)
