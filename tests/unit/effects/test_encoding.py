"""Unit tests for the configurable output ``encoding`` effect."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from video_uniq_engine.effects import EFFECT_REGISTRY, EffectContext, compose_filter, plan_effect
from video_uniq_engine.effects.encoding import ENCODING_NAME, plan_encoding
from video_uniq_engine.effects.registry import EFFECT_REGISTRY as REGISTRY
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import build_profile
from video_uniq_engine.schemas.effect.encoding_params import X264_PRESETS, EncodingParams
from video_uniq_engine.schemas.effect.models import EncodingSettings
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo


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


def _context(*, seed: int = 42, has_audio: bool = True) -> EffectContext:
    """Build a stage context for encoding planning."""
    return EffectContext(
        source=_media(has_audio=has_audio),
        input_duration=2.0,
        seed=seed,
        strip_fps=False,
        has_audio=has_audio,
    )


def _params(**overrides: object) -> EncodingParams:
    """Build encoding parameters with optional overrides."""
    return EncodingParams(**overrides)


def test_encoding_is_registered_with_strict_defaults() -> None:
    """The registry exposes encoding, its model and the fixed output defaults."""
    definition = EFFECT_REGISTRY[ENCODING_NAME]
    params = EncodingParams()

    assert definition.params_model is EncodingParams
    assert definition.planner is plan_encoding
    assert definition.group is None
    assert definition.normalizes_geometry is False
    assert (params.crf_min, params.crf_max) == (18, 18)
    assert params.preset == "veryfast"
    assert (params.audio_bitrate_min, params.audio_bitrate_max) == (192, 192)
    assert params.faststart is True
    assert REGISTRY[ENCODING_NAME] is definition


def test_encoding_accepts_every_standard_x264_preset() -> None:
    """Every documented x264 preset is accepted by the closed schema."""
    assert X264_PRESETS == (
        "ultrafast",
        "superfast",
        "veryfast",
        "faster",
        "fast",
        "medium",
        "slow",
        "slower",
        "veryslow",
        "placebo",
    )
    for preset in X264_PRESETS:
        assert EncodingParams(preset=preset).preset == preset


def test_encoding_accepts_the_full_valid_bounds() -> None:
    """CRF and AAC bitrate limits are inclusive and typed strictly."""
    params = EncodingParams(
        crf_min=0,
        crf_max=51,
        preset="placebo",
        audio_bitrate_min=64,
        audio_bitrate_max=320,
        faststart=False,
    )

    assert (params.crf_min, params.crf_max) == (0, 51)
    assert (params.audio_bitrate_min, params.audio_bitrate_max) == (64, 320)
    assert params.faststart is False


@pytest.mark.parametrize(
    "overrides",
    [
        {"crf_min": -1},
        {"crf_max": 52},
        {"crf_min": 20, "crf_max": 19},
        {"crf_min": 18.5},
        {"crf_max": "18"},
        {"preset": "turbo"},
        {"preset": "VERYFAST"},
        {"preset": 5},
        {"audio_bitrate_min": 63},
        {"audio_bitrate_max": 321},
        {"audio_bitrate_min": 200, "audio_bitrate_max": 192},
        {"audio_bitrate_min": 192.0},
        {"audio_bitrate_max": True},
        {"faststart": "yes"},
        {"faststart": 1},
        {"unknown": 18},
    ],
)
def test_invalid_encoding_params_are_rejected(overrides: dict[str, object]) -> None:
    """Invalid bounds, types, presets and unknown fields fail validation."""
    with pytest.raises(ValidationError):
        EncodingParams.model_validate(overrides)


def test_build_profile_validates_encoding_params() -> None:
    """A profile canonicalizes valid encoding params and rejects invalid ones."""
    valid = build_profile("test/encoding-valid", (ProfileEffect(name="encoding", params={}),))
    invalid = ProfileEffect(name="encoding", params={"crf_max": 52})

    assert valid.effects[0].params == EncodingParams().model_dump(mode="json")
    with pytest.raises(EngineError) as excinfo:
        build_profile("test/encoding-invalid", (invalid,))
    assert excinfo.value.code == "invalid_job"


def test_recipe_version_changes_only_with_encoding_params() -> None:
    """Equal encoding recipes hash identically; a range change hashes differently."""
    left = build_profile(
        "p",
        (ProfileEffect(name="encoding", params={"crf_min": 18, "crf_max": 18}),),
    )
    same = build_profile(
        "p",
        (ProfileEffect(name="encoding", params={"crf_min": 18, "crf_max": 18}),),
    )
    changed = build_profile(
        "p",
        (ProfileEffect(name="encoding", params={"crf_min": 18, "crf_max": 20}),),
    )

    assert left.recipe_version == same.recipe_version
    assert left.recipe_version != changed.recipe_version


def test_plan_encoding_resolves_ranges_deterministically_from_seed() -> None:
    """Ranged CRF and bitrate choices stay in bounds and replay per seed."""
    params = EncodingParams(
        crf_min=10,
        crf_max=30,
        preset="fast",
        audio_bitrate_min=96,
        audio_bitrate_max=160,
        faststart=False,
    )
    effect = ProfileEffect(name="encoding", params=params.model_dump(mode="json"))

    first = plan_effect(effect, _context(seed=42))
    replay = plan_effect(effect, _context(seed=42))
    entry = first.applied_effects[0]

    assert first.filter_complex is None
    assert first.segments is None
    assert first.geometry is None
    assert entry.name == "encoding"
    assert entry.applied is True
    assert entry.reason is None
    assert entry.params["crf_min"] == 10
    assert entry.params["crf_max"] == 30
    assert 10 <= entry.params["crf"] <= 30
    assert 96 <= entry.params["audio_bitrate"] <= 160
    assert entry.params["preset"] == "fast"
    assert entry.params["faststart"] is False
    assert first.encoding == EncodingSettings(
        crf=entry.params["crf"],
        preset="fast",
        audio_bitrate=entry.params["audio_bitrate"],
        faststart=False,
    )
    assert replay.encoding == first.encoding
    assert replay.applied_effects == first.applied_effects


@pytest.mark.parametrize("seed", [0, 2**64 - 1])
def test_extreme_seeds_resolve_inside_the_ranges(seed: int) -> None:
    """Boundary job seeds still select valid values inside the ranges."""
    params = _params(
        crf_min=0,
        crf_max=51,
        audio_bitrate_min=64,
        audio_bitrate_max=320,
    )

    plan = plan_encoding(_context(seed=seed), params)
    entry = plan.applied_effects[0]

    assert 0 <= entry.params["crf"] <= 51
    assert 64 <= entry.params["audio_bitrate"] <= 320
    assert 0 <= plan.encoding.crf <= 51 if plan.encoding is not None else False


def test_fixed_ranges_ignore_the_seed() -> None:
    """A min == max range is a fixed value regardless of the job seed."""
    params = _params(
        crf_min=0,
        crf_max=0,
        audio_bitrate_min=64,
        audio_bitrate_max=64,
    )

    first = plan_encoding(_context(seed=1), params)
    second = plan_encoding(_context(seed=2**64 - 1), params)

    assert first.encoding == second.encoding
    assert first.encoding == EncodingSettings(
        crf=0,
        preset="veryfast",
        audio_bitrate=64,
        faststart=True,
    )


def test_ranged_selection_varies_across_seeds_within_bounds() -> None:
    """A wide range eventually selects different points for different seeds."""
    params = _params(crf_min=0, crf_max=51, audio_bitrate_min=64, audio_bitrate_max=320)
    values = {plan_encoding(_context(seed=seed), params).encoding for seed in range(8)}

    assert len(values) > 1


def test_encoding_only_profile_uses_a_passthrough_graph() -> None:
    """An encoding-only profile renders through the existing null/anull graph."""
    profile = build_profile(
        "test/encoding-only",
        (ProfileEffect(name="encoding", params={"crf_min": 28, "crf_max": 28}),),
    )

    plan = plan_profile(_media(), profile, 42, "8.0.0")

    assert compose_filter(plan.plans, has_audio=True) == ("[0:v:0]null[vout];[0:a:0]anull[aout]")
    assert plan.encoding is not None
    assert plan.encoding.crf == 28
    assert [effect.name for effect in plan.effects] == ["encoding"]
    assert plan.effects[0].applied is True
    assert plan.effects[0].reason is None


def test_encoding_does_not_change_other_filter_graphs_or_order() -> None:
    """Combining encoding with filters keeps graphs and manifest order intact."""
    base = build_profile(
        "test/base",
        (
            ProfileEffect(name="rotate", params={}),
            ProfileEffect(
                name="brightness",
                params={"brightness_min": 1.1, "brightness_max": 1.1},
            ),
        ),
    )
    with_encoding = build_profile(
        "test/with-encoding",
        (
            ProfileEffect(name="rotate", params={}),
            ProfileEffect(name="encoding", params={"crf_min": 28, "crf_max": 28}),
            ProfileEffect(
                name="brightness",
                params={"brightness_min": 1.1, "brightness_max": 1.1},
            ),
        ),
    )

    base_plan = plan_profile(_media(), base, 42, "8.0.0")
    encoding_plan = plan_profile(_media(), with_encoding, 42, "8.0.0")

    assert compose_filter(base_plan.plans, has_audio=True) == compose_filter(
        encoding_plan.plans,
        has_audio=True,
    )
    assert [effect.name for effect in encoding_plan.effects] == [
        "rotate",
        "encoding",
        "brightness",
    ]
    assert encoding_plan.encoding == EncodingSettings(crf=28)
