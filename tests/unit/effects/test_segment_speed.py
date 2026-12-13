"""Unit tests for the segment-speed effect."""

import hashlib
import random
from pathlib import Path

import pytest

from video_uniq_engine.effects import EFFECT_REGISTRY, EffectContext
from video_uniq_engine.effects.color import COLOR_EFFECT_NAMES
from video_uniq_engine.effects.segment_speed import (
    build_filter,
    build_segments,
    effect_seed,
    plan_segment_speed,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.job.models import SegmentSpeedParams
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.schemas.result.models import Segment


def _params(**overrides: float) -> SegmentSpeedParams:
    """Build effect parameters with optional overrides."""
    return SegmentSpeedParams(**overrides)


def test_effect_seed_matches_sha256_contract() -> None:
    """The effect seed is derived from SHA-256, not from ``random`` or ``hash``."""
    expected = int.from_bytes(
        hashlib.sha256(b"42:segment_speed").digest()[:8],
        "big",
    )
    assert effect_seed(42) == expected


def test_effect_seed_changes_with_job_seed() -> None:
    """Different job seeds produce different effect-local seeds."""
    assert effect_seed(1) != effect_seed(2)


def test_build_segments_is_deterministic_for_same_seed() -> None:
    """One job and seed always give the same segments and graph."""
    first = build_segments(10.0, 30.0, _params(), 42)
    second = build_segments(10.0, 30.0, _params(), 42)

    assert first == second
    assert build_filter(first, True) == build_filter(second, True)


def test_build_segments_differ_for_another_seed() -> None:
    """A different seed changes the sampled lengths and speeds."""
    first = build_segments(10.0, 30.0, _params(), 42)
    second = build_segments(10.0, 30.0, _params(), 43)

    assert first != second


def test_rng_draws_length_before_speed() -> None:
    """The RNG order is fixed: first the segment length, then its speed."""
    duration, fps, seed = 10.0, 30.0, 42
    params = _params()
    rng = random.Random(effect_seed(seed))
    length = rng.uniform(duration * params.intensity_min, duration * params.intensity_max)
    speed = rng.uniform(params.factor_min, params.factor_max)

    segments = build_segments(duration, fps, params, seed)
    expected_frames = max(2, int(round(length * fps)))
    segment = segments[0]

    assert segment.speed == speed
    assert segment.start == 0.0
    assert segment.end * fps == pytest.approx(expected_frames, abs=1e-9)


def test_segments_respect_intensity_minimum_and_speed_range() -> None:
    """Every segment is long enough and every speed stays inside the params."""
    duration, fps = 20.0, 25.0
    params = _params()
    segments = build_segments(duration, fps, params, 7)
    minimum = max(2 / fps, 0.05)

    for segment in segments:
        assert segment.end - segment.start >= minimum - 1e-9
        assert params.factor_min <= segment.speed <= params.factor_max
        assert segment.end - segment.start <= params.intensity_max * duration + 1 / fps


def test_segments_are_contiguous_and_frame_aligned() -> None:
    """Segment boundaries are contiguous frame multiples of the source rate."""
    fps = 30.0
    segments = build_segments(12.0, fps, _params(), 11)

    assert segments[0].start == 0.0
    for previous, current in zip(segments, segments[1:], strict=False):
        assert current.start == previous.end
        assert current.start * fps == pytest.approx(round(current.start * fps), abs=1e-9)
    assert segments[-1].end * fps == pytest.approx(round(segments[-1].end * fps), abs=1e-9)


def test_short_tail_is_merged_into_the_last_segment() -> None:
    """No segment shorter than the minimum survives at the end."""
    fps = 30.0
    segments = build_segments(9.98, fps, _params(), 3)
    minimum = max(2 / fps, 0.05)

    assert all(segment.end - segment.start >= minimum - 1e-9 for segment in segments)
    assert segments[-1].end * fps == pytest.approx(round(9.98 * fps), abs=1e-9)


def test_very_short_video_produces_one_segment_without_a_loop() -> None:
    """A three-frame video is one valid segment, not an empty trim."""
    segments = build_segments(3 / 30, 30.0, _params(), 5)

    assert len(segments) == 1
    assert segments[0].start == 0.0
    assert segments[0].end == pytest.approx(3 / 30)


def test_two_frame_video_produces_one_segment() -> None:
    """The absolute minimum of two frames is still renderable."""
    segments = build_segments(2 / 30, 30.0, _params(), 5)

    assert len(segments) == 1
    assert segments[0].end == pytest.approx(2 / 30)


@pytest.mark.parametrize(("duration", "fps"), [(0.0, 30.0), (-1.0, 30.0), (1.0, 0.0)])
def test_invalid_timeline_is_rejected(duration: float, fps: float) -> None:
    """Non-positive duration or fps fails before any render work."""
    with pytest.raises(EngineError) as excinfo:
        build_segments(duration, fps, _params(), 1)

    assert excinfo.value.code == "invalid_video"


def test_fewer_than_two_frames_is_rejected() -> None:
    """A one-frame video cannot satisfy the two-frame segment minimum."""
    with pytest.raises(EngineError) as excinfo:
        build_segments(1 / 30, 30.0, _params(), 1)

    assert excinfo.value.code == "video_too_short"


def test_filter_graph_contains_video_and_audio_branches() -> None:
    """The graph uses trim/setpts, atrim/asetpts/atempo and concat."""
    segments = [
        Segment(start=0.0, end=1.0, speed=1.02),
        Segment(start=1.0, end=2.0, speed=0.98),
    ]

    graph = build_filter(segments, has_audio=True)

    assert "[0:v:0]trim=start=0.000000:end=1.000000" in graph
    assert "setpts=(PTS-STARTPTS)/1.020000[v0]" in graph
    assert "[0:a:0]atrim=start=1.000000:end=2.000000" in graph
    assert (
        "asetpts=PTS-STARTPTS,atempo=0.980000,apad,"
        "atrim=start=0:end=1.020408,asetpts=PTS-STARTPTS[a1]" in graph
    )
    assert "[v0][v1]concat=n=2:v=1:a=0[vout]" in graph
    assert "[a0][a1]concat=n=2:v=0:a=1[aout]" in graph


def test_each_audio_branch_is_padded_to_its_scaled_video_duration() -> None:
    """Per-segment atempo latency is compensated before concat."""
    segments = [
        Segment(start=0.0, end=1.0, speed=0.5),
        Segment(start=1.0, end=2.5, speed=2.0),
    ]

    graph = build_filter(segments, has_audio=True)

    assert graph.count("apad") == len(segments)
    assert "atempo=0.500000,apad,atrim=start=0:end=2.000000" in graph
    assert "atempo=2.000000,apad,atrim=start=0:end=0.750000" in graph


def test_filter_graph_without_audio_has_no_audio_branches() -> None:
    """A silent source produces only the video filter chain."""
    graph = build_filter([Segment(start=0.0, end=1.0, speed=1.0)], has_audio=False)

    assert "atrim" not in graph
    assert "atempo" not in graph
    assert "[aout]" not in graph
    assert "[v0]concat=n=1:v=1:a=0[vout]" in graph


def test_filter_graph_strips_fps_for_ffmpeg8() -> None:
    """FFmpeg 8 needs ``strip_fps`` to keep distinct scaled timestamps."""
    segments = [
        Segment(start=0.0, end=1.0, speed=2.0),
        Segment(start=1.0, end=2.0, speed=0.5),
    ]

    graph = build_filter(segments, has_audio=True, strip_fps=True)

    assert graph.count(":strip_fps=1") == len(segments)
    assert "setpts=(PTS-STARTPTS)/2.000000:strip_fps=1[v0]" in graph
    assert "setpts=(PTS-STARTPTS)/0.500000:strip_fps=1[v1]" in graph


def test_empty_segment_list_is_rejected() -> None:
    """An empty plan is a programming error, not an empty trim."""
    with pytest.raises(EngineError) as excinfo:
        build_filter([], has_audio=False)

    assert excinfo.value.code == "invalid_effect"


def test_registry_is_an_explicit_effect_dictionary() -> None:
    """The registry maps every supported effect without plugin imports."""
    assert set(EFFECT_REGISTRY) == {
        "segment_speed",
        "brightness",
        "contrast",
        "saturation",
        "gamma",
        "gamma_rgb",
        "hue_shift",
        "hue_saturation",
        "curves",
        "colorbalance_shadows",
        "colorbalance_midtones",
        "lut3d",
        "rotate",
        "crop",
        "pad",
        "aspect_ratio_fill",
        "crop_zoom",
        "vignette",
        "overlay",
        "ghost_composite",
        "pip_composite",
        "zoom_breathing",
        "camera_jitter",
        "rotation_wobble",
        "random_zoom_jumps",
        "gate_weave",
        "brightness_flicker",
        "micro_cuts",
        "noise_main",
        "noise_dust",
        "noise_grain",
        "unsharp",
        "pixel_perturb",
        "particles",
        "dilate",
        "erode",
        "edge_detect",
        "dct_perturb",
        "speed",
        "frame_blend",
        "frame_repeat",
        "frame_ghosting",
        "time_trim",
        "audio_pitch",
        "audio_rate",
        "audio_volume",
        "audio_bass",
        "audio_midrange",
        "audio_treble",
        "audio_echo",
        "audio_reverb",
        "audio_noise",
        "audio_stereo_swap",
        "audio_phaser",
        "audio_stereo_widen",
        "loudnorm",
        "audio_spectral_poison",
        "audio_replace",
    }
    definition = EFFECT_REGISTRY["segment_speed"]
    assert definition.params_model is SegmentSpeedParams
    assert definition.planner is plan_segment_speed
    assert definition.normalizes_geometry is False
    standalone = {
        "segment_speed",
        "pixel_perturb",
        "particles",
        "frame_ghosting",
        "time_trim",
        "audio_replace",
    }
    assert EFFECT_REGISTRY["dct_perturb"].normalizes_geometry is True
    assert all(
        entry.normalizes_geometry
        for name, entry in EFFECT_REGISTRY.items()
        if entry.group is None and name not in standalone
    )
    assert all(
        entry.group == "color" and not entry.normalizes_geometry
        for name, entry in EFFECT_REGISTRY.items()
        if name in COLOR_EFFECT_NAMES
    )


def test_plan_segment_speed_returns_a_composable_effect_plan() -> None:
    """The effect exposes segments, a stage graph, geometry and QC expectations."""
    source = MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=2.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=2.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )
    context = EffectContext(
        source=source,
        input_duration=2.0,
        seed=42,
        strip_fps=True,
        has_audio=True,
    )

    plan = plan_segment_speed(context, _params())

    assert plan.segments == tuple(build_segments(2.0, 30.0, _params(), 42))
    assert plan.filter_complex is not None
    assert "[vin]" in plan.filter_complex
    assert "[0:v:0]" not in plan.filter_complex
    assert plan.filter_complex.count(":strip_fps=1") == len(plan.segments)
    expected = sum((segment.end - segment.start) / segment.speed for segment in plan.segments)
    assert plan.expected_duration == pytest.approx(expected)
    assert 1.9 < plan.expected_duration < 2.1
    assert plan.geometry == Geometry(width=320, height=240)
    assert plan.qc_profile.temporal_mapping == "segment_map"
    assert plan.qc_profile.audio == "preserve"
