"""Unit tests for color planning, donor RNG order and LUT3D integration."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.effects.color import (
    COLOR_EFFECT_MODELS,
    COLOR_EFFECT_NAMES,
    COLORBALANCE_JITTER,
    plan_color_effect,
    plan_color_group,
)
from video_uniq_engine.effects.lut3d import LUT_SIZE
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.color_params import (
    BrightnessParams,
    ColorbalanceMidtonesParams,
    ColorbalanceShadowsParams,
    ContrastParams,
    CurvesParams,
    GammaParams,
    GammaRgbParams,
    HueSaturationParams,
    HueShiftParams,
    SaturationParams,
)
from video_uniq_engine.schemas.effect.models import EffectDefinition
from video_uniq_engine.schemas.job.models import SegmentSpeedParams
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.schemas.result.models import AppliedEffect

_DONOR_NAMES = (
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
)


def _source(
    *,
    width: int = 320,
    height: int = 240,
    duration: float = 2.0,
    pix_fmt: str | None = None,
    color_range: str | None = None,
    colorspace: str | None = None,
) -> MediaInfo:
    """Build one probe result for planning."""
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
        pix_fmt=pix_fmt,
        color_range=color_range,
        colorspace=colorspace,
    )


def _context(seed: int = 6, **source: Any) -> EffectContext:
    """Build an effect context around one probe result."""
    return EffectContext(
        source=_source(**source),
        input_duration=2.0,
        seed=seed,
        strip_fps=False,
        has_audio=True,
    )


def _params(name: str, **overrides: Any) -> BaseModel:
    """Build typed parameters for one color effect."""
    model = COLOR_EFFECT_MODELS[name]
    return model(**overrides)


def _entry(plan: Any, name: str) -> AppliedEffect:
    """Return the manifest entry of one color effect."""
    assert plan.applied_effects is not None
    return next(entry for entry in plan.applied_effects if entry.name == name)


def _write_cube(path: Path) -> Path:
    """Write one minimal valid 8-cubed cube."""
    rows = [
        f"{red / 7:.6f} {green / 7:.6f} {blue / 7:.6f}"
        for blue in range(LUT_SIZE)
        for green in range(LUT_SIZE)
        for red in range(LUT_SIZE)
    ]
    path.write_text(
        'TITLE "synthetic"\nLUT_3D_SIZE 8\n' + "\n".join(rows) + "\n",
        encoding="utf-8",
    )
    return path


def _donor_draws(seed: int) -> dict[str, Any]:
    """Replay the donor draw order independently of the planner."""
    brightness = BrightnessParams()
    contrast = ContrastParams()
    saturation = SaturationParams()
    gamma = GammaParams()
    gamma_rgb = GammaRgbParams()
    hue_shift = HueShiftParams()
    hue_saturation = HueSaturationParams()
    curves = CurvesParams()
    shadows = ColorbalanceShadowsParams()
    midtones = ColorbalanceMidtonesParams()
    rng = random.Random(seed)
    draws: dict[str, Any] = {
        "brightness": rng.uniform(brightness.brightness_min, brightness.brightness_max),
        "contrast": rng.uniform(contrast.contrast_min, contrast.contrast_max),
        "saturation": rng.uniform(saturation.saturation_min, saturation.saturation_max),
        "gamma": rng.uniform(gamma.gamma_min, gamma.gamma_max),
        "gamma_r": rng.uniform(gamma_rgb.gamma_rgb_min, gamma_rgb.gamma_rgb_max),
        "gamma_g": rng.uniform(gamma_rgb.gamma_rgb_min, gamma_rgb.gamma_rgb_max),
        "gamma_b": rng.uniform(gamma_rgb.gamma_rgb_min, gamma_rgb.gamma_rgb_max),
        "hue_shift": rng.uniform(hue_shift.hue_shift_min, hue_shift.hue_shift_max),
        "hue_saturation": rng.uniform(
            hue_saturation.hue_saturation_min,
            hue_saturation.hue_saturation_max,
        ),
    }
    probability = rng.uniform(curves.curves_probability_min, curves.curves_probability_max)
    roll = rng.random()
    curve: dict[str, Any] = {"probability": probability, "roll": roll}
    if roll < probability:
        if rng.random() < 0.5:
            curve.update(
                branch="preset",
                preset=rng.choice(["darker", "lighter", "increase_contrast"]),
            )
        else:
            mode = rng.choice(["exp", "linear"])
            value = rng.uniform(0.4, 0.7) if mode == "exp" else rng.uniform(0.7, 1.0)
            curve.update(branch="custom", mode=mode, value=value)
    draws["curves"] = curve

    def coupled(low: float, high: float) -> tuple[float, float, float]:
        base = rng.uniform(low, high)
        return tuple(
            max(low, min(high, base + rng.uniform(-COLORBALANCE_JITTER, COLORBALANCE_JITTER)))
            for _ in range(3)
        )

    draws["shadows"] = coupled(
        shadows.colorbalance_shadows_min,
        shadows.colorbalance_shadows_max,
    )
    draws["midtones"] = coupled(
        midtones.colorbalance_midtones_min,
        midtones.colorbalance_midtones_max,
    )
    lut_rng = random.Random(seed + 960)
    draws["lut_threshold"] = lut_rng.uniform(0.3, 0.5)
    draws["lut_roll"] = lut_rng.random()
    draws["lut_applied"] = draws["lut_roll"] >= draws["lut_threshold"]
    draws["lut_opacity"] = lut_rng.uniform(0.15, 0.35)
    return draws


def test_every_donor_color_effect_is_registered_once() -> None:
    """The catalog exposes all 11 names, in donor order, exactly once."""
    assert COLOR_EFFECT_NAMES == _DONOR_NAMES
    assert len(COLOR_EFFECT_NAMES) == len(set(COLOR_EFFECT_NAMES)) == 11
    color_entries = {
        name: definition
        for name, definition in EFFECT_REGISTRY.items()
        if isinstance(definition, EffectDefinition) and definition.group == "color"
    }
    assert set(color_entries) == set(_DONOR_NAMES)
    assert all(not definition.normalizes_geometry for definition in color_entries.values())


def test_eq_parameters_merge_into_one_filter_and_manifest_keeps_typed_params() -> None:
    """Five eq-compatible effects become one ``eq`` filter in donor order."""
    entries = (
        ("brightness", _params("brightness", brightness_min=1.1, brightness_max=1.1)),
        ("contrast", _params("contrast", contrast_min=1.2, contrast_max=1.2)),
        ("saturation", _params("saturation", saturation_min=1.3, saturation_max=1.3)),
        ("gamma", _params("gamma", gamma_min=1.1, gamma_max=1.1)),
        ("gamma_rgb", _params("gamma_rgb", gamma_rgb_min=1.05, gamma_rgb_max=1.05)),
    )

    plan = plan_color_group(_context(seed=42), entries)

    assert plan.filter_complex is not None
    assert plan.filter_complex.count("eq=") == 1
    assert "brightness=0.100000" in plan.filter_complex
    assert "contrast=1.200000" in plan.filter_complex
    assert "saturation=1.300000" in plan.filter_complex
    assert "gamma=1.100000" in plan.filter_complex
    assert "gamma_r=1.050000:gamma_g=1.050000:gamma_b=1.050000" in plan.filter_complex
    brightness = _entry(plan, "brightness")
    assert brightness.params["brightness_min"] == 1.1
    assert brightness.params["brightness_max"] == 1.1
    assert brightness.params["brightness"] == pytest.approx(1.1)
    assert _entry(plan, "gamma_rgb").params["gamma_r"] == pytest.approx(1.05)


def test_brightness_translates_to_the_ffmpeg_additive_space() -> None:
    """A donor-neutral 1.0 brightness becomes FFmpeg's additive 0.0."""
    neutral = (("brightness", _params("brightness", brightness_min=1.0, brightness_max=1.0)),)
    active = (("brightness", _params("brightness", brightness_min=1.18, brightness_max=1.18)),)

    neutral_plan = plan_color_group(_context(), neutral)
    active_plan = plan_color_group(_context(), active)

    assert "brightness=0.000000" in (neutral_plan.filter_complex or "")
    assert _entry(neutral_plan, "brightness").params["brightness"] == pytest.approx(1.0)
    assert "brightness=0.180000" in (active_plan.filter_complex or "")
    assert _entry(active_plan, "brightness").params["brightness"] == pytest.approx(1.18)


def test_all_neutral_color_values_merge_into_neutral_ffmpeg_parameters() -> None:
    """The neutral donor values stay neutral after the eq/hue/colorbalance merge."""
    entries = (
        ("brightness", _params("brightness", brightness_min=1.0, brightness_max=1.0)),
        ("contrast", _params("contrast", contrast_min=1.0, contrast_max=1.0)),
        ("saturation", _params("saturation", saturation_min=1.0, saturation_max=1.0)),
        ("gamma", _params("gamma", gamma_min=1.0, gamma_max=1.0)),
        ("gamma_rgb", _params("gamma_rgb", gamma_rgb_min=1.0, gamma_rgb_max=1.0)),
        ("hue_shift", _params("hue_shift", hue_shift_min=0.0, hue_shift_max=0.0)),
        (
            "hue_saturation",
            _params("hue_saturation", hue_saturation_min=1.0, hue_saturation_max=1.0),
        ),
        (
            "colorbalance_shadows",
            _params(
                "colorbalance_shadows",
                colorbalance_shadows_min=0.0,
                colorbalance_shadows_max=0.0,
            ),
        ),
        (
            "colorbalance_midtones",
            _params(
                "colorbalance_midtones",
                colorbalance_midtones_min=0.0,
                colorbalance_midtones_max=0.0,
            ),
        ),
    )

    plan = plan_color_group(_context(), entries)
    graph = plan.filter_complex or ""

    assert (
        "eq=brightness=0.000000:contrast=1.000000:saturation=1.000000:"
        "gamma=1.000000:gamma_r=1.000000:gamma_g=1.000000:gamma_b=1.000000"
    ) in graph
    assert "hue=h=0.000000:s=1.000000" in graph
    balance = "rs=0.000000:gs=0.000000:bs=0.000000:rm=0.000000:gm=0.000000:bm=0.000000"
    assert f"colorbalance={balance}" in graph
    assert all(entry.applied is True for entry in plan.applied_effects or ())
    assert _entry(plan, "brightness").params["brightness"] == pytest.approx(1.0)
    assert _entry(plan, "gamma_rgb").params["gamma_r"] == pytest.approx(1.0)
    assert _entry(plan, "colorbalance_midtones").params["bm"] == pytest.approx(0.0)


def test_gamma_rgb_draws_three_independent_values_in_rgb_order() -> None:
    """The three channels are drawn separately, in R, G, B order."""
    entries = (("gamma_rgb", _params("gamma_rgb", gamma_rgb_min=0.1, gamma_rgb_max=3.0)),)
    expected = random.Random(123)
    red, green, blue = (expected.uniform(0.1, 3.0) for _ in range(3))

    plan = plan_color_group(_context(seed=123), entries)
    params = _entry(plan, "gamma_rgb").params

    assert params["gamma_r"] == pytest.approx(round(red, 6))
    assert params["gamma_g"] == pytest.approx(round(green, 6))
    assert params["gamma_b"] == pytest.approx(round(blue, 6))
    assert len({params["gamma_r"], params["gamma_g"], params["gamma_b"]}) == 3


def test_donor_rng_order_is_a_regression_contract() -> None:
    """The full draw sequence matches the donor replay even for shuffled entries."""
    shuffled = (
        ("lut3d", _params("lut3d", lut3d_file="cool.cube")),
        ("colorbalance_midtones", _params("colorbalance_midtones")),
        ("gamma_rgb", _params("gamma_rgb")),
        ("hue_saturation", _params("hue_saturation")),
        ("brightness", _params("brightness")),
        ("curves", _params("curves")),
        ("contrast", _params("contrast")),
        ("colorbalance_shadows", _params("colorbalance_shadows")),
        ("gamma", _params("gamma")),
        ("saturation", _params("saturation")),
        ("hue_shift", _params("hue_shift")),
    )
    expected = _donor_draws(6)

    plan = plan_color_group(_context(seed=6), shuffled)

    assert _entry(plan, "brightness").params["brightness"] == pytest.approx(
        round(expected["brightness"], 6)
    )
    assert _entry(plan, "contrast").params["contrast"] == pytest.approx(
        round(expected["contrast"], 6)
    )
    assert _entry(plan, "saturation").params["saturation"] == pytest.approx(
        round(expected["saturation"], 6)
    )
    assert _entry(plan, "gamma").params["gamma"] == pytest.approx(round(expected["gamma"], 6))
    gamma_rgb = _entry(plan, "gamma_rgb").params
    assert gamma_rgb["gamma_r"] == pytest.approx(round(expected["gamma_r"], 6))
    assert gamma_rgb["gamma_g"] == pytest.approx(round(expected["gamma_g"], 6))
    assert gamma_rgb["gamma_b"] == pytest.approx(round(expected["gamma_b"], 6))
    assert _entry(plan, "hue_shift").params["hue_shift"] == pytest.approx(
        round(expected["hue_shift"], 6)
    )
    assert _entry(plan, "hue_saturation").params["hue_saturation"] == pytest.approx(
        round(expected["hue_saturation"], 6)
    )
    curves = _entry(plan, "curves")
    assert curves.params["probability"] == pytest.approx(
        round(expected["curves"]["probability"], 6)
    )
    assert curves.params["roll"] == pytest.approx(round(expected["curves"]["roll"], 6))
    assert expected["curves"]["branch"] == "custom"
    assert curves.params["branch"] == "custom"
    assert curves.params["mode"] == expected["curves"]["mode"] == "linear"
    assert curves.params["master"] == f"0/0 1/{expected['curves']['value']:.2f}"
    assert curves.applied is True
    shadows = _entry(plan, "colorbalance_shadows").params
    assert [shadows[key] for key in ("rs", "gs", "bs")] == [
        round(value, 6) for value in expected["shadows"]
    ]
    midtones = _entry(plan, "colorbalance_midtones").params
    assert [midtones[key] for key in ("rm", "gm", "bm")] == [
        round(value, 6) for value in expected["midtones"]
    ]
    lut = _entry(plan, "lut3d")
    assert lut.params["skip_threshold"] == pytest.approx(round(expected["lut_threshold"], 6))
    assert lut.params["skip_roll"] == pytest.approx(round(expected["lut_roll"], 6))
    assert expected["lut_applied"] is True
    assert lut.applied is True
    assert lut.params["lut3d_file"] == "cool.cube"
    assert lut.params["opacity"] == pytest.approx(round(expected["lut_opacity"], 6))
    assert plan.filter_complex is not None
    assert plan.filter_complex.index("eq=") < plan.filter_complex.index("hue=")
    assert plan.filter_complex.index("hue=") < plan.filter_complex.index("curves=")
    assert plan.filter_complex.index("curves=") < plan.filter_complex.index("colorbalance=")
    assert "lut3d=file=" in plan.filter_complex


def test_curves_probability_skip_is_explicit() -> None:
    """A probability skip returns ``applied=false`` with a machine reason."""
    entries = (
        ("curves", _params("curves", curves_probability_min=0.0, curves_probability_max=0.0)),
    )

    plan = plan_color_group(_context(), entries)
    entry = _entry(plan, "curves")

    assert entry.applied is False
    assert entry.reason == "curves_probability_skip"
    assert plan.filter_complex is None
    assert plan.qc_profile.color_adjusted is False


def test_curves_preset_branch_matches_the_donor() -> None:
    """The preset branch draws ``darker``/``lighter`` from the donor list."""
    entries = (("curves", _params("curves")),)

    plan = plan_color_group(_context(seed=4), entries)
    entry = _entry(plan, "curves")

    assert entry.applied is True
    assert entry.params["branch"] == "preset"
    assert entry.params["preset"] in {"darker", "lighter", "increase_contrast"}
    assert f"curves=preset={entry.params['preset']}" in (plan.filter_complex or "")


def test_curves_custom_branch_keeps_the_donor_expression() -> None:
    """The custom branch draws a mode and a master curve value."""
    entries = (("curves", _params("curves")),)

    plan = plan_color_group(_context(seed=7), entries)
    entry = _entry(plan, "curves")

    assert entry.applied is True
    assert entry.params["branch"] == "custom"
    assert entry.params["mode"] == "exp"
    assert str(entry.params["master"]).startswith("0/0 ")
    assert "curves=master='0/0 " in (plan.filter_complex or "")


def test_colorbalance_clamps_to_the_configured_range_not_minus_one() -> None:
    """Jitter is clamped to the configured bounds, not to ``[-1, 1]``."""
    entries = (
        (
            "colorbalance_shadows",
            _params(
                "colorbalance_shadows",
                colorbalance_shadows_min=0.12,
                colorbalance_shadows_max=0.12,
            ),
        ),
        (
            "colorbalance_midtones",
            _params(
                "colorbalance_midtones",
                colorbalance_midtones_min=0.1,
                colorbalance_midtones_max=0.11,
            ),
        ),
    )

    plan = plan_color_group(_context(seed=99), entries)
    shadows = _entry(plan, "colorbalance_shadows").params
    midtones = _entry(plan, "colorbalance_midtones").params

    assert (shadows["rs"], shadows["gs"], shadows["bs"]) == (0.12, 0.12, 0.12)
    for key in ("rm", "gm", "bm"):
        assert 0.1 <= midtones[key] <= 0.11
    assert "rs=0.120000:gs=0.120000:bs=0.120000" in (plan.filter_complex or "")


def test_lut3d_uses_seed_plus_960_and_the_explicit_file() -> None:
    """The LUT stream is independent from the color stream and pins its file."""
    entries = (("lut3d", _params("lut3d", lut3d_file="cool.cube")),)
    expected = random.Random(960 + 6)
    threshold = expected.uniform(0.3, 0.5)
    roll = expected.random()
    assert roll >= threshold
    opacity = expected.uniform(0.15, 0.35)

    plan = plan_color_group(_context(seed=6), entries)
    entry = _entry(plan, "lut3d")

    assert entry.applied is True
    assert entry.params["skip_threshold"] == pytest.approx(round(threshold, 6))
    assert entry.params["skip_roll"] == pytest.approx(round(roll, 6))
    assert entry.params["opacity"] == pytest.approx(round(opacity, 6))
    assert plan.filter_complex is not None
    assert "lut3d=file=" in plan.filter_complex
    assert "blend=all_mode=normal" in plan.filter_complex


def test_lut3d_skip_threshold_returns_a_reason() -> None:
    """A skipped LUT is an explicit manifest entry, never a silent no-op."""
    entries = (
        (
            "lut3d",
            _params(
                "lut3d",
                lut3d_file="cool.cube",
                lut3d_channel_skip_min=1.0,
                lut3d_channel_skip_max=1.0,
            ),
        ),
    )

    plan = plan_color_group(_context(seed=6), entries)
    entry = _entry(plan, "lut3d")

    assert entry.applied is False
    assert entry.reason == "lut3d_skipped"
    assert plan.filter_complex is None


def test_lut3d_missing_profile_file_is_not_applied() -> None:
    """A missing named LUT is reported, and the RNG order is unchanged."""
    entries = (
        (
            "lut3d",
            _params(
                "lut3d",
                lut3d_file="missing.cube",
                lut3d_channel_skip_min=0.0,
                lut3d_channel_skip_max=0.0,
            ),
        ),
    )

    plan = plan_color_group(_context(seed=6), entries)
    entry = _entry(plan, "lut3d")

    assert entry.applied is False
    assert entry.reason == "lut_missing"
    assert "opacity" not in entry.params
    assert plan.filter_complex is None


def test_lut3d_empty_pool_is_not_applied(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty pool skips with a reason instead of failing the render."""
    monkeypatch.setattr("video_uniq_engine.effects.lut3d.LUT_ROOT", tmp_path)
    entries = (
        (
            "lut3d",
            _params("lut3d", lut3d_channel_skip_min=0.0, lut3d_channel_skip_max=0.0),
        ),
    )

    plan = plan_color_group(_context(seed=6), entries)

    assert _entry(plan, "lut3d").applied is False
    assert _entry(plan, "lut3d").reason == "lut_pool_empty"
    assert plan.filter_complex is None


def test_lut3d_pool_choice_is_sorted_and_reproducible(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Creation order does not change the deterministically chosen pool member."""
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    _write_cube(first / "b.cube")
    _write_cube(first / "a.cube")
    _write_cube(second / "a.cube")
    _write_cube(second / "b.cube")
    entries = (
        (
            "lut3d",
            _params("lut3d", lut3d_channel_skip_min=0.0, lut3d_channel_skip_max=0.0),
        ),
    )

    monkeypatch.setattr("video_uniq_engine.effects.lut3d.LUT_ROOT", first)
    first_plan = plan_color_group(_context(seed=11), entries)
    monkeypatch.setattr("video_uniq_engine.effects.lut3d.LUT_ROOT", second)
    second_plan = plan_color_group(_context(seed=11), entries)

    first_name = _entry(first_plan, "lut3d").params["lut3d_file"]
    second_name = _entry(second_plan, "lut3d").params["lut3d_file"]
    assert first_name == second_name
    assert first_name in {"a.cube", "b.cube"}
    assert (first_plan.filter_complex or "").replace(str(first), "") == (
        second_plan.filter_complex or ""
    ).replace(str(second), "")


def test_lut3d_opacity_one_skips_the_blend_graph(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A full-opacity LUT is applied directly without a split/blend overhead."""
    _write_cube(tmp_path / "unit.cube")
    monkeypatch.setattr("video_uniq_engine.effects.lut3d.LUT_ROOT", tmp_path)
    entries = (
        (
            "lut3d",
            _params(
                "lut3d",
                lut3d_file="unit.cube",
                lut3d_channel_skip_min=0.0,
                lut3d_channel_skip_max=0.0,
                lut3d_opacity_min=1.0,
                lut3d_opacity_max=1.0,
            ),
        ),
    )

    plan = plan_color_group(_context(seed=6), entries)

    assert "split=2" not in (plan.filter_complex or "")
    assert "blend=all_mode=normal" not in (plan.filter_complex or "")
    assert "lut3d=file=" in (plan.filter_complex or "")


def test_lut3d_symlink_escape_is_a_permanent_asset_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A symlink inside the pool cannot be used to read an outside cube."""
    outside = _write_cube(tmp_path / "outside.cube")
    root = tmp_path / "pool"
    root.mkdir()
    (root / "link.cube").symlink_to(outside)
    monkeypatch.setattr("video_uniq_engine.effects.lut3d.LUT_ROOT", root)
    entries = (
        (
            "lut3d",
            _params(
                "lut3d",
                lut3d_file="link.cube",
                lut3d_channel_skip_min=0.0,
                lut3d_channel_skip_max=0.0,
            ),
        ),
    )

    with pytest.raises(EngineError) as excinfo:
        plan_color_group(_context(seed=6), entries)

    assert excinfo.value.code == "asset_invalid"


def test_malformed_pool_cube_is_a_permanent_invalid_asset(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A selected cube must pass the 8-cubed parser before it reaches FFmpeg."""
    (tmp_path / "broken.cube").write_text('TITLE "broken"\nLUT_3D_SIZE 8\n', encoding="utf-8")
    monkeypatch.setattr("video_uniq_engine.effects.lut3d.LUT_ROOT", tmp_path)
    entries = (
        (
            "lut3d",
            _params(
                "lut3d",
                lut3d_file="broken.cube",
                lut3d_channel_skip_min=0.0,
                lut3d_channel_skip_max=0.0,
            ),
        ),
    )

    with pytest.raises(EngineError) as excinfo:
        plan_color_group(_context(seed=6), entries)

    assert excinfo.value.code == "invalid_asset"


def test_full_range_source_is_canonicalized_before_color_math() -> None:
    """A full-range source is converted to tv/BT.709 before eq and the LUT."""
    entries = (
        ("brightness", _params("brightness", brightness_min=1.1, brightness_max=1.1)),
        (
            "lut3d",
            _params(
                "lut3d",
                lut3d_file="cool.cube",
                lut3d_channel_skip_min=0.0,
                lut3d_channel_skip_max=0.0,
                lut3d_opacity_min=1.0,
                lut3d_opacity_max=1.0,
            ),
        ),
    )

    plan = plan_color_group(
        _context(seed=6, pix_fmt="yuvj420p", color_range="pc", colorspace="bt709"),
        entries,
    )

    graph = plan.filter_complex or ""
    assert graph.startswith("[vin]scale=in_color_matrix=bt709:out_color_matrix=bt709:")
    assert "in_range=pc:out_range=tv,format=yuv420p,eq=" in graph
    assert graph.index("scale=") < graph.index("eq=") < graph.index("lut3d=")
    assert plan.qc_profile.output_color is not None
    assert plan.qc_profile.output_color.color_range == "tv"
    assert plan.qc_profile.output_color.colorspace == "bt709"


def test_untagged_canonical_source_pins_range_and_matrix_explicitly() -> None:
    """FFmpeg 7 and 8 infer different tags for an untagged canonical source."""
    entries = (("brightness", _params("brightness", brightness_min=1.1, brightness_max=1.1)),)

    plan = plan_color_group(_context(seed=6, pix_fmt="yuv420p"), entries)

    assert (plan.filter_complex or "").startswith(
        "[vin]scale=in_color_matrix=bt709:out_color_matrix=bt709:"
        "in_range=tv:out_range=tv,format=yuv420p,eq="
    )


def test_skipped_color_stage_still_keeps_the_canonical_prefix() -> None:
    """A skip cannot leave a full-range output behind the QC color contract."""
    entries = (
        ("curves", _params("curves", curves_probability_min=0.0, curves_probability_max=0.0)),
    )

    plan = plan_color_group(
        _context(seed=6, pix_fmt="yuv420p10le", color_range="pc", colorspace="bt709"),
        entries,
    )

    graph = plan.filter_complex or ""
    assert "scale=in_color_matrix=bt709:out_color_matrix=bt709" in graph
    assert graph.endswith(",format=yuv420p[vout]")


def test_color_plan_preserves_geometry_duration_and_audio() -> None:
    """Color planning never changes frame size, duration or stream count."""
    entries = (("brightness", _params("brightness")),)

    plan = plan_color_group(_context(seed=6, width=360, height=240), entries)

    assert plan.segments is None
    assert plan.expected_duration == 2.0
    assert plan.geometry == Geometry(width=360, height=240)
    assert plan.qc_profile.expected_geometry == Geometry(width=360, height=240)
    assert plan.qc_profile.audio == "preserve"
    assert plan.qc_profile.color_adjusted is True


def test_plan_color_effect_rejects_unknown_parameter_models() -> None:
    """The single-effect planner only accepts color-wave parameter models."""
    with pytest.raises(EngineError) as excinfo:
        plan_color_effect(_context(), SegmentSpeedParams())

    assert excinfo.value.code == "invalid_effect"


def test_duplicate_color_entries_are_rejected_before_any_draw() -> None:
    """A duplicated effect would replay a draw and is a permanent recipe error."""
    entries = (
        ("brightness", _params("brightness")),
        ("brightness", _params("brightness")),
    )

    with pytest.raises(EngineError) as excinfo:
        plan_color_group(_context(), entries)

    assert excinfo.value.code == "invalid_job"


def test_unknown_color_entries_are_rejected_before_any_draw() -> None:
    """The group planner cannot be used as a generic filter registry."""
    entries = (("not_a_color", _params("brightness")),)

    with pytest.raises(EngineError) as excinfo:
        plan_color_group(_context(), entries)

    assert excinfo.value.code == "unknown_effect"


def test_empty_color_group_is_rejected() -> None:
    """A color stage needs at least one effect."""
    with pytest.raises(EngineError) as excinfo:
        plan_color_group(_context(), ())

    assert excinfo.value.code == "invalid_job"
