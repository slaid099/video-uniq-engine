"""Unit tests for the explicit effect catalog and plan composition."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Literal

import pytest
from pydantic import ValidationError
from tests.fixtures.profiles import TEST_EFFECT_NAME

from video_uniq_engine.effects import (
    EffectContext,
    EffectPlan,
    compose_filter,
    merge_qc_profiles,
    plan_effect,
)
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import (
    FLOOR_PSNR_MIN,
    FLOOR_SSIM_MIN,
    FLOOR_VMAF_MIN,
    Geometry,
    QcExpectations,
    QcProfile,
)
from video_uniq_engine.schemas.result.models import Segment


def _media(*, has_audio: bool = True) -> MediaInfo:
    """Build a small source description for planning."""
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=2.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=2.0 if has_audio else None,
        video_streams=1,
        audio_streams=1 if has_audio else 0,
        other_streams=0,
    )


def _context(*, has_audio: bool = True) -> EffectContext:
    """Build a standard effect context."""
    return EffectContext(
        source=_media(has_audio=has_audio),
        input_duration=2.0,
        seed=42,
        strip_fps=False,
        has_audio=has_audio,
    )


def _empty_plan(*, audio: Literal["preserve", "drop"] = "preserve") -> EffectPlan:
    """Build a duration-preserving plan that emits no filter graph."""
    return EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=2.0,
        geometry=None,
        qc_profile=QcProfile(temporal_mapping="identity", audio=audio),
    )


def test_plan_effect_rejects_unknown_names() -> None:
    """An unregistered effect name is a permanent ``unknown_effect``."""
    with pytest.raises(EngineError) as excinfo:
        plan_effect(ProfileEffect(name="missing/effect", params={}), _context())

    assert excinfo.value.code == "unknown_effect"


def test_plan_effect_rejects_invalid_typed_parameters() -> None:
    """Parameters outside the effect model are a permanent ``invalid_job``."""
    effect = ProfileEffect(name="segment_speed", params={"intensity_min": 0.0})

    with pytest.raises(EngineError) as excinfo:
        plan_effect(effect, _context())

    assert excinfo.value.code == "invalid_job"


def test_compose_single_effect_restores_source_labels() -> None:
    """A single segment-speed graph keeps its original FFmpeg labels."""
    plan = plan_effect(ProfileEffect(name="segment_speed", params={}), _context())

    graph = compose_filter([plan], has_audio=True)

    assert graph.startswith("[0:v:0]trim=start=")
    assert "[0:a:0]atrim=start=" in graph
    assert graph.endswith("[aout]")
    assert "[vin]" not in graph and "[ain]" not in graph


def test_compose_chains_two_effects_in_profile_order(test_effect: object) -> None:
    """A test-only effect composes through EffectPlan after segment speed."""
    del test_effect
    first = plan_effect(ProfileEffect(name="segment_speed", params={}), _context())
    second = plan_effect(ProfileEffect(name=TEST_EFFECT_NAME, params={}), _context())

    graph = compose_filter([first, second], has_audio=True)

    assert "hflip" in graph
    assert graph.index("trim=start=") < graph.index("hflip")
    assert "[vstage0]hflip[vout]" in graph
    assert graph.endswith("[aout]")
    assert "[0:a:0]anull[aout]" not in graph


def test_compose_keeps_audio_when_an_effect_does_not_touch_it() -> None:
    """A video-only stage cannot silently drop the source audio."""
    plan = EffectPlan(
        segments=None,
        filter_complex="[vin]hflip[vout]",
        expected_duration=2.0,
        geometry=None,
        qc_profile=QcProfile(temporal_mapping="identity"),
    )

    graph = compose_filter([plan], has_audio=True)

    assert graph == "[0:v:0]hflip[vout];[0:a:0]anull[aout]"


def test_compose_without_a_graph_falls_back_to_passthrough() -> None:
    """A profile of duration-preserving no-op plans still maps both streams."""
    graph = compose_filter([_empty_plan()], has_audio=True)

    assert graph == "[0:v:0]null[vout];[0:a:0]anull[aout]"


def test_compose_rejects_audio_from_a_silent_source() -> None:
    """A graph that produces audio when the source has none is invalid."""
    plan = EffectPlan(
        segments=None,
        filter_complex="[vin]hflip[vout];[ain]anull[aout]",
        expected_duration=2.0,
        geometry=None,
        qc_profile=QcProfile(temporal_mapping="identity"),
    )

    with pytest.raises(EngineError) as excinfo:
        compose_filter([plan], has_audio=False)

    assert excinfo.value.code == "invalid_effect"


@pytest.mark.parametrize(
    "graph",
    [
        "[vin]hflip[c]",
        "[vin]hflip[vout];[ain]anull[aother]",
    ],
)
def test_compose_rejects_malformed_effect_graphs(graph: str) -> None:
    """Every stage must expose a video output and close its audio input."""
    plan = EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=2.0,
        geometry=None,
        qc_profile=QcProfile(temporal_mapping="identity"),
    )

    with pytest.raises(EngineError) as excinfo:
        compose_filter([plan], has_audio=True)

    assert excinfo.value.code == "invalid_effect"


def test_merge_qc_profiles_keeps_segment_mapping_and_geometry() -> None:
    """A temporal effect wins the timing mode and geometry is preserved."""
    segments = (Segment(start=0.0, end=2.0, speed=1.0),)
    geometry = Geometry(width=320, height=240)
    temporal = EffectPlan(
        segments=segments,
        filter_complex="[vin]null[vout]",
        expected_duration=2.0,
        geometry=geometry,
        qc_profile=QcProfile(
            temporal_mapping="segment_map",
            expected_geometry=geometry,
            audio="preserve",
        ),
    )
    identity = _empty_plan()

    merged = merge_qc_profiles([temporal, identity])

    assert merged.temporal_mapping == "segment_map"
    assert merged.expected_geometry == geometry
    assert merged.audio == "preserve"


def test_merge_qc_profiles_uses_the_last_stage_geometry() -> None:
    """A chained profile expects the geometry produced by its final stage."""
    first = EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=2.0,
        geometry=Geometry(width=320, height=240),
        qc_profile=QcProfile(temporal_mapping="identity"),
    )
    second = EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=2.0,
        geometry=Geometry(width=640, height=480),
        qc_profile=QcProfile(temporal_mapping="identity"),
    )

    merged = merge_qc_profiles([first, second])

    assert merged.expected_geometry == Geometry(width=640, height=480)


def test_merge_qc_profiles_drops_audio_when_an_effect_requires_it() -> None:
    """One dropped-audio effect makes the merged profile expect silence."""
    merged = merge_qc_profiles([_empty_plan(audio="drop")])

    assert merged.audio == "drop"


def test_plan_effect_propagates_explicit_qc_thresholds(test_effect: object) -> None:
    """An effect definition may relax thresholds to the floors and scope VMAF."""
    del test_effect
    plan = plan_effect(ProfileEffect(name=TEST_EFFECT_NAME, params={}), _context())

    merged = merge_qc_profiles([_empty_plan(), plan])

    assert (plan.qc_profile.ssim_min, plan.qc_profile.psnr_min) == (0.25, 5.0)
    assert plan.qc_profile.vmaf_min == 1.0
    assert plan.qc_profile.vmaf_applicable is False
    assert (merged.ssim_min, merged.psnr_min, merged.vmaf_min) == (0.25, 5.0, 1.0)
    assert merged.vmaf_applicable is False


def test_merge_qc_profiles_keeps_an_explicit_threshold_over_default() -> None:
    """A default threshold from a later stage does not erase an explicit one."""
    explicit = EffectPlan(
        segments=None,
        filter_complex=None,
        expected_duration=2.0,
        geometry=None,
        qc_profile=QcProfile(
            temporal_mapping="identity",
            ssim_min=0.5,
            psnr_min=12.0,
            vmaf_min=10.0,
            face_ssim_min=0.72,
            face_psnr_min=19.0,
            face_match_ratio_min=0.65,
            face_confidence_ratio_min=0.55,
            face_sample_fps=2.0,
            face_max_width=256,
        ),
    )

    merged = merge_qc_profiles([explicit, _empty_plan()])

    assert (merged.ssim_min, merged.psnr_min, merged.vmaf_min) == (0.5, 12.0, 10.0)
    assert merged.face_ssim_min == 0.72
    assert merged.face_psnr_min == 19.0
    assert merged.face_match_ratio_min == 0.65
    assert merged.face_confidence_ratio_min == 0.55
    assert merged.face_sample_fps == 2.0
    assert merged.face_max_width == 256


def test_merge_qc_profiles_keeps_the_safest_explicit_guard_threshold() -> None:
    """Chained visual transforms compose their calibration without dropping guards."""
    crop = plan_effect(ProfileEffect(name="crop", params={}), _context())
    jitter = plan_effect(ProfileEffect(name="camera_jitter", params={}), _context())

    merged = merge_qc_profiles([crop, jitter])

    assert merged.ssim_min == pytest.approx(0.43 * 0.60)
    assert merged.psnr_min == pytest.approx(6.826377)
    assert merged.vmaf_min == 1.0
    assert merged.vmaf_applicable is False


def test_micro_cuts_uses_calibrated_geometry_thresholds() -> None:
    """The geometry-normalizing cut pre-pass carries its own calibrated floors."""
    plan = plan_effect(ProfileEffect(name="micro_cuts", params={}), _context())
    merged = merge_qc_profiles([plan])

    assert (plan.qc_profile.ssim_min, plan.qc_profile.psnr_min) == (0.81, 21.7)
    assert plan.qc_profile.vmaf_min == 56.4
    assert plan.qc_profile.vmaf_applicable is True
    assert (merged.ssim_min, merged.psnr_min, merged.vmaf_min) == (0.81, 21.7, 56.4)


def test_visual_effects_have_calibrated_per_effect_thresholds() -> None:
    """Each visual transform keeps its own safe thresholds above the schema floors."""
    from video_uniq_engine.effects import EFFECT_REGISTRY

    calibrated: dict[str, tuple[float, float, float, bool]] = {}
    for name, definition in EFFECT_REGISTRY.items():
        overrides = definition.qc_thresholds
        if overrides is None:
            continue
        assert overrides.ssim_min is not None and overrides.psnr_min is not None
        assert overrides.vmaf_min is not None
        assert overrides.ssim_min >= FLOOR_SSIM_MIN
        assert overrides.psnr_min >= FLOOR_PSNR_MIN
        assert overrides.vmaf_min >= FLOOR_VMAF_MIN
        calibrated[name] = (
            overrides.ssim_min,
            overrides.psnr_min,
            overrides.vmaf_min,
            definition.vmaf_applicable,
        )

    assert calibrated["encoding"] == (0.71, 21.5, 27.7, True)
    assert calibrated["crop"] == (0.43, 7.6, 1.0, False)
    assert calibrated["micro_cuts"] == (0.81, 21.7, 56.4, True)
    assert len(set(calibrated.values())) > 20


def test_crop_meta_declares_vmaf_inapplicable_in_merged_profile() -> None:
    """A scoped VMAF inapplicability survives merging with a later stage."""
    plan = plan_effect(ProfileEffect(name="crop", params={}), _context())
    merged = merge_qc_profiles([plan, _empty_plan()])

    assert plan.qc_profile.vmaf_applicable is False
    assert merged.vmaf_applicable is False
    assert (merged.ssim_min, merged.psnr_min, merged.vmaf_min) == (0.43, 7.6, 1.0)


def test_merge_rejects_an_unvalidated_threshold_copy() -> None:
    """A threshold lowered through an unchecked model copy is rejected."""
    plan = plan_effect(ProfileEffect(name="crop", params={}), _context())
    broken = replace(
        plan,
        qc_profile=plan.qc_profile.model_copy(update={"ssim_min": 0.01}),
    )

    with pytest.raises(ValidationError):
        merge_qc_profiles([broken])


def test_spectral_poison_does_not_declare_global_silence() -> None:
    """Near-Nyquist poison keeps normal audio guards unless the source is silent."""
    params = {
        "audio_spectral_poison_channel_skip_min": 0.0,
        "audio_spectral_poison_channel_skip_max": 0.0,
    }
    plan = plan_effect(
        ProfileEffect(name="audio_spectral_poison", params=params),
        _context(),
    )

    assert plan.qc_profile.expect is None
    effective = plan.qc_profile.expect or QcExpectations()
    assert effective.audio_silence is False
    assert effective.audio_clipping is False
