"""Unit tests for zoom jumps, gate weave, flicker and micro cuts."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from video_uniq_engine.effects.humanize import (
    generate_zoom_jump_positions,
    plan_brightness_flicker,
    plan_gate_weave,
    plan_random_zoom_jumps,
)
from video_uniq_engine.effects.micro_cuts import (
    build_micro_cuts_filter,
    plan_micro_cuts,
)
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.schemas.effect.params import (
    BrightnessFlickerParams,
    GateWeaveParams,
    MicroCutsParams,
    RandomZoomJumpsParams,
)
from video_uniq_engine.schemas.media.models import MediaInfo


def _context(
    *,
    width: int = 320,
    height: int = 240,
    duration: float = 6.0,
    seed: int = 11,
    has_audio: bool = True,
) -> EffectContext:
    """Build an effect context for a synthetic source."""
    source = MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=duration,
        width=width,
        height=height,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=duration,
        audio_duration=duration if has_audio else None,
        video_streams=1,
        audio_streams=1 if has_audio else 0,
        other_streams=0,
    )
    return EffectContext(
        source=source,
        input_duration=duration,
        seed=seed,
        strip_fps=True,
        has_audio=has_audio,
    )


def test_random_zoom_jumps_skips_a_short_clip() -> None:
    """Under three seconds the donor keeps the stream untouched."""
    plan = plan_random_zoom_jumps(_context(duration=2.9), RandomZoomJumpsParams())

    assert plan.filter_complex is None
    assert plan.expected_duration == 2.9


def test_random_zoom_jumps_builds_mid_clip_push_ins() -> None:
    """Active jumps use a frame-evaluated overscan crop."""
    plan = plan_random_zoom_jumps(_context(duration=3.0), RandomZoomJumpsParams())

    assert plan.filter_complex is not None
    assert "trunc(iw*(" in plan.filter_complex
    assert "between(t," in plan.filter_complex
    assert ":eval=frame," in plan.filter_complex
    assert "crop='max(2,min(iw,320))'" in plan.filter_complex
    assert "'max(2,min(ih,240))'" in plan.filter_complex


def test_zoom_jump_positions_stay_away_from_the_edges() -> None:
    """Positions live between 20 and 80 percent and are sorted."""
    positions = generate_zoom_jump_positions(random.Random(2), 2, 0.3, 3.0)

    assert len(positions) == 2
    assert positions == tuple(sorted(positions))
    for start, end in positions:
        assert 0.6 <= start <= 2.4
        assert abs((end - start) - 0.3) < 1e-9


def test_zoom_jump_positions_can_be_empty() -> None:
    """A window that does not fit the timeline yields no positions."""
    assert generate_zoom_jump_positions(random.Random(2), 2, 0.5, 0.4) == ()
    assert generate_zoom_jump_positions(random.Random(2), 0, 0.2, 3.0) == ()


def test_gate_weave_skips_a_short_clip() -> None:
    """Under two seconds random per-frame offsets are not worth it."""
    plan = plan_gate_weave(_context(duration=1.9), GateWeaveParams())

    assert plan.filter_complex is None


def test_gate_weave_moves_the_crop_without_exposing_edges() -> None:
    """Gate weave offsets a crop inside an overscan with random seeds."""
    plan = plan_gate_weave(_context(duration=2.0), GateWeaveParams())

    assert plan.filter_complex is not None
    assert "random(0)" in plan.filter_complex
    assert "random(2)" in plan.filter_complex
    assert "+t*0" in plan.filter_complex
    assert "'max(2,min(ih,240))'" in plan.filter_complex
    assert plan.filter_complex.startswith("[vin]scale=")


def test_brightness_flicker_skips_a_short_clip() -> None:
    """Under two seconds the donor disables the geq flicker."""
    plan = plan_brightness_flicker(_context(duration=1.9), BrightnessFlickerParams())

    assert plan.filter_complex is None


def test_brightness_flicker_returns_to_yuv420p() -> None:
    """geq keeps chroma identity, crops an odd frame and ends in yuv420p."""
    plan = plan_brightness_flicker(
        _context(width=321, height=240, duration=2.0),
        BrightnessFlickerParams(),
    )

    assert plan.filter_complex is not None
    assert "geq=lum=" in plan.filter_complex
    assert "cb='cb(X,Y)':cr='cr(X,Y)'" in plan.filter_complex
    assert "random(N)" in plan.filter_complex and "random(N+1)" in plan.filter_complex
    assert plan.filter_complex.endswith(",crop=320:240,format=yuv420p[vout]")


def test_micro_cuts_skips_a_short_clip() -> None:
    """Under five seconds micro cuts are disabled, like the donor."""
    plan = plan_micro_cuts(_context(duration=4.9), MicroCutsParams())

    assert plan.prepass_filter_complex is None
    assert plan.filter_complex is None
    assert plan.expected_duration == 4.9


def test_micro_cuts_normalizes_an_odd_source_even_when_skipped() -> None:
    """A skipped pre-pass still crops an odd frame to even dimensions."""
    plan = plan_micro_cuts(_context(width=321, height=241, duration=4.9), MicroCutsParams())

    assert plan.prepass_filter_complex == ("[0:v:0]crop=320:240[vout];[0:a:0]anull[aout]")
    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)


def test_micro_cuts_jump_cut_shortens_the_timeline() -> None:
    """Jump cuts remove donor windows and keep A/V in one concat graph."""
    plan = plan_micro_cuts(_context(duration=6.0), MicroCutsParams())

    assert plan.prepass_filter_complex is not None
    assert plan.expected_duration < 6.0
    assert "trim=start=" in plan.prepass_filter_complex
    assert "atrim=start=" in plan.prepass_filter_complex
    assert "concat=" in plan.prepass_filter_complex
    assert "crop=320:240" in plan.prepass_filter_complex
    assert plan.qc_profile.intentional_solid_windows == ()


def test_micro_cuts_jump_cut_declares_the_cut_timeline() -> None:
    """A jump cut publishes the remaining source segments for QC mapping."""
    plan = plan_micro_cuts(_context(duration=6.0), MicroCutsParams())

    assert plan.segments is not None
    assert len(plan.segments) >= 2
    assert all(segment.speed == 1.0 for segment in plan.segments)
    assert sum(segment.end - segment.start for segment in plan.segments) == pytest.approx(
        plan.expected_duration
    )
    assert plan.qc_profile.expected_duration == pytest.approx(plan.expected_duration)


def test_micro_cuts_black_flash_declares_an_unmapped_duration_change() -> None:
    """Inserted black has no source segment map, only declared solid windows."""
    plan = plan_micro_cuts(
        _context(duration=6.0),
        MicroCutsParams(micro_cuts_mode="black_flash"),
    )

    assert plan.segments is None
    assert plan.qc_profile.expected_duration == pytest.approx(plan.expected_duration)
    assert plan.qc_profile.frame_comparison == "warn"


def test_micro_cuts_black_flash_lengthens_the_timeline() -> None:
    """Black flashes insert color and silence clips between source segments."""
    plan = plan_micro_cuts(
        _context(duration=6.0),
        MicroCutsParams(micro_cuts_mode="black_flash"),
    )

    assert plan.prepass_filter_complex is not None
    assert plan.expected_duration > 6.0
    assert "color=c=black:s=320x240" in plan.prepass_filter_complex
    assert "anullsrc=channel_layout=stereo:sample_rate=48000" in plan.prepass_filter_complex


def test_micro_cuts_black_flash_declares_every_inserted_window() -> None:
    """Every inserted black clip gets an output-time QC window."""
    plan = plan_micro_cuts(
        _context(duration=6.0),
        MicroCutsParams(micro_cuts_mode="black_flash"),
    )

    windows = plan.qc_profile.intentional_solid_windows
    assert plan.prepass_filter_complex is not None
    assert len(windows) == plan.prepass_filter_complex.count("color=c=black")
    assert len(windows) >= 1
    assert [window.start for window in windows] == sorted(window.start for window in windows)
    assert all(window.end <= plan.expected_duration + 1e-9 for window in windows)
    assert plan.qc_profile.expected_geometry == plan.geometry


def test_micro_cuts_without_audio_has_no_audio_branches() -> None:
    """A silent source produces a video-only pre-pass."""
    plan = plan_micro_cuts(_context(duration=6.0, has_audio=False), MicroCutsParams())

    assert plan.prepass_filter_complex is not None
    assert "atrim" not in plan.prepass_filter_complex
    assert "anullsrc" not in plan.prepass_filter_complex
    assert plan.prepass_filter_complex.endswith("[vout]")


def test_build_micro_cuts_filter_handles_empty_positions() -> None:
    """No positions means no graph and an unchanged duration."""
    graph, duration = build_micro_cuts_filter(
        6.0,
        [],
        0.1,
        width=320,
        height=240,
        fps=30.0,
        has_audio=True,
        mode="jump_cut",
    )

    assert graph is None
    assert duration == 6.0


def test_build_micro_cuts_filter_merges_overlapping_cuts() -> None:
    """Overlapping cut windows never produce negative or duplicate segments."""
    graph, duration = build_micro_cuts_filter(
        6.0,
        [5.9, 5.95],
        0.2,
        width=320,
        height=240,
        fps=30.0,
        has_audio=True,
        mode="jump_cut",
    )

    assert graph is not None
    assert abs(duration - 5.9) < 1e-9


def test_micro_cuts_plan_is_seed_deterministic() -> None:
    """The same seed replays the pre-pass; another seed changes it."""
    first = plan_micro_cuts(_context(seed=5), MicroCutsParams())
    second = plan_micro_cuts(_context(seed=5), MicroCutsParams())
    other = plan_micro_cuts(_context(seed=6), MicroCutsParams())

    assert first.prepass_filter_complex == second.prepass_filter_complex
    assert first.expected_duration == second.expected_duration
    assert first.prepass_filter_complex != other.prepass_filter_complex
