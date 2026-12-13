"""Unit tests for pre-pass ordering, geometry contracts and odd sources."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.effects import EffectPlan, merge_qc_profiles
from video_uniq_engine.effects.plan import skip_plan, source_geometry
from video_uniq_engine.effects.temporal_draws import shufflable_order
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.planning import _merge_prepasses, plan_profile
from video_uniq_engine.render.profiles import build_profile, profile_normalizes_geometry
from video_uniq_engine.schemas.effect.models import EffectContext
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile


def _source(*, width: int = 320, height: int = 240, duration: float = 6.0) -> MediaInfo:
    """Build a source description for planning."""
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=duration,
        width=width,
        height=height,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=duration,
        audio_duration=duration,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
    )


def _effect(name: str) -> ProfileEffect:
    """Build a default-parameter profile entry."""
    return ProfileEffect(name=name, params={})


def _prepass_plan(graph: str | None) -> EffectPlan:
    """Build a minimal plan carrying a pre-pass graph."""
    return EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=6.0,
        geometry=None,
        qc_profile=QcProfile(),
        prepass_filter_complex=graph,
    )


def test_prepass_is_planned_only_from_the_first_effect() -> None:
    """Micro cuts first produce a pre-pass and a normal second stage."""
    profile = build_profile("test/prepass-first", (_effect("micro_cuts"), _effect("rotate")))

    plan = plan_profile(_source(), profile, 42, "8.0.0")

    assert plan.prepass_filter_complex is not None
    assert "trim=start=" in plan.prepass_filter_complex
    assert plan.plans[1].filter_complex is not None
    assert "rotate=" in plan.plans[1].filter_complex


def test_prepass_rejects_a_late_pre_pass_effect() -> None:
    """A pre-pass after another effect is a permanent recipe error."""
    profile = build_profile("test/prepass-late", (_effect("rotate"), _effect("micro_cuts")))

    with pytest.raises(EngineError) as excinfo:
        plan_profile(_source(), profile, 42, "8.0.0")

    assert excinfo.value.code == "invalid_job"
    assert "first" in excinfo.value.message


def test_merge_prepass_rejects_multiple_pre_passes() -> None:
    """At most one effect may declare a pre-pass graph."""
    assert _merge_prepasses(_prepass_plan("[0:v:0]null[vout]"), 0, None, None, None)[0] is not None
    with pytest.raises(EngineError) as duplicated:
        _merge_prepasses(
            _prepass_plan("[0:v:0]null[vout]"),
            1,
            "[0:v:0]null[vout]",
            None,
            None,
        )
    with pytest.raises(EngineError) as late:
        _merge_prepasses(_prepass_plan("[0:v:0]null[vout]"), 2, None, None, None)

    assert duplicated.value.code == "invalid_job"
    assert late.value.code == "invalid_job"


def test_merge_prepass_ignores_plans_without_a_prepass() -> None:
    """A plan without a pre-pass keeps the current accumulator unchanged."""
    assert _merge_prepasses(_prepass_plan(None), 3, "kept", None, None) == (
        "kept",
        None,
        None,
    )


def test_merge_qc_profiles_rejects_odd_geometry() -> None:
    """The merged QC contract can never promise an odd frame size."""
    plan = _prepass_plan(None)
    plan = EffectPlan(
        segments=plan.segments,
        filter_complex=plan.filter_complex,
        expected_duration=plan.expected_duration,
        geometry=Geometry(width=321, height=240),
        qc_profile=QcProfile(expected_geometry=Geometry(width=321, height=240)),
    )

    with pytest.raises(EngineError) as excinfo:
        merge_qc_profiles([plan])

    assert excinfo.value.code == "invalid_job"


def test_frame_ghosting_follows_the_donor_shufflable_order() -> None:
    """Ghosting and color replay seed + 50 and stay before temporal."""
    profile = build_profile(
        "test/donor-shufflable",
        (_effect("speed"), _effect("brightness"), _effect("frame_ghosting")),
    )

    for seed in (3, 42, 999):
        plan = plan_profile(_source(), profile, seed, "8.0.0")
        names = [effect.name for effect in plan.effects]
        expected = [
            "brightness" if category == "color" else category
            for category in shufflable_order(seed)
            if category in {"color", "frame_ghosting"}
        ]

        assert names[:2] == expected
        assert names[2] == "speed"


def test_frame_ghosting_is_planned_before_the_timeline_graph() -> None:
    """A profile listing speed first still renders ghosting before setpts."""
    profile = build_profile(
        "test/ghosting-before-timeline",
        (
            ProfileEffect(name="speed", params={"speed_min": 2.0, "speed_max": 2.0}),
            ProfileEffect(
                name="frame_ghosting",
                params={
                    "frame_ghosting_channel_skip_min": 0.0,
                    "frame_ghosting_channel_skip_max": 0.0,
                },
            ),
        ),
    )
    plan = None
    for seed in range(5000):
        candidate = plan_profile(_source(), profile, seed, "8.0.0")
        by_name = {effect.name: effect for effect in candidate.effects}
        if by_name["speed"].applied and by_name["frame_ghosting"].applied:
            plan = candidate
            break
    assert plan is not None, "no seed activates both speed and frame_ghosting"

    filters = [stage.filter_complex or "" for stage in plan.plans]
    ghosting = next(index for index, graph in enumerate(filters) if "tblend" in graph)
    speed = next(index for index, graph in enumerate(filters) if "setpts" in graph)
    assert ghosting < speed


def test_profile_geometry_capability_matches_its_effects() -> None:
    """Only geometry-wave profiles may accept an odd source frame."""
    odd_ok = build_profile("test/odd-ok", (_effect("rotate"),))
    legacy = build_profile("test/odd-legacy", (_effect("segment_speed"),))

    assert profile_normalizes_geometry(odd_ok) is True
    assert profile_normalizes_geometry(legacy) is False


@pytest.mark.parametrize(
    "names",
    [
        ("micro_cuts", "crop"),
        ("crop", "camera_jitter"),
        ("crop", "vignette"),
    ],
)
def test_chained_geometry_profiles_plan_from_the_previous_stage(
    names: tuple[str, str],
) -> None:
    """A later effect plans against the geometry produced by the earlier one."""
    profile = build_profile(
        "test/chain-" + "-".join(names),
        tuple(_effect(name) for name in names),
    )

    plan = plan_profile(_source(), profile, 42, "8.0.0")

    assert plan.qc_profile.expected_geometry is not None
    assert plan.plans[-1].geometry == plan.qc_profile.expected_geometry
    assert plan.plans[0].geometry is not None
    assert plan.plans[-1].geometry is not None
    if names[-1] in {"camera_jitter", "vignette"}:
        assert plan.plans[-1].geometry == plan.plans[0].geometry
    else:
        assert plan.plans[-1].geometry.width <= plan.plans[0].geometry.width
        assert plan.plans[-1].geometry.height <= plan.plans[0].geometry.height


def test_skip_plan_declares_even_geometry_for_an_odd_source() -> None:
    """A skipped geometry effect still declares and performs normalization."""
    source = _source(width=321, height=241)
    context = EffectContext(
        source=source,
        input_duration=1.0,
        seed=3,
        strip_fps=True,
        has_audio=True,
    )

    plan = skip_plan(context)

    assert plan.filter_complex == "[vin]crop=320:240[vout]"
    assert plan.geometry == source_geometry(context)
    assert plan.geometry == Geometry(width=320, height=240)
