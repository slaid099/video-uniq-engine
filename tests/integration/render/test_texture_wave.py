"""Integration tests for the texture effect wave and its render contract."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_assertions import (
    assert_measurable_change,
    assert_render_contract,
)
from tests.integration.render.wave_helpers import (
    read_result,
    register_effect,
    render,
)

pytestmark = pytest.mark.integration

# Each active case is paired with a neutral or skipped variant of the same
# effect, so the test proves the filter is wired into the production graph.
# The tuple is (minimum summed Y/U/V delta from the source, maximum SSIM,
# minimum mean absolute pixel delta). Zero-mean grain leaves the per-frame
# averages almost unchanged, so its proof is the pixel term and SSIM.
WAVE_CASES: list[
    tuple[str, dict[str, Any], dict[str, Any], tuple[float | None, float, float | None]]
] = [
    (
        "noise_main",
        {"noise_main_min": 60, "noise_main_max": 60},
        {"noise_main_min": 0, "noise_main_max": 0},
        (0.5, 0.999, None),
    ),
    (
        "noise_dust",
        {
            "noise_dust_probability_min": 1.0,
            "noise_dust_probability_max": 1.0,
            "noise_dust_min": 40,
            "noise_dust_max": 40,
        },
        {"noise_dust_probability_min": 0.0, "noise_dust_probability_max": 0.0},
        (0.3, 0.999, None),
    ),
    (
        "noise_grain",
        {
            "noise_grain_probability_min": 1.0,
            "noise_grain_probability_max": 1.0,
            "noise_grain_min": 40,
            "noise_grain_max": 40,
        },
        {"noise_grain_probability_min": 0.0, "noise_grain_probability_max": 0.0},
        (None, 0.999, 2.0),
    ),
    (
        "unsharp",
        {"unsharp_min": 2.0, "unsharp_max": 2.0},
        {"unsharp_min": 0.0, "unsharp_max": 0.0},
        (0.1, 0.999, None),
    ),
    (
        "pixel_perturb",
        {
            "pixel_perturb_probability_min": 1.0,
            "pixel_perturb_probability_max": 1.0,
            "pixel_perturb_strength_min": 10.0,
            "pixel_perturb_strength_max": 10.0,
        },
        {"pixel_perturb_probability_min": 0.0, "pixel_perturb_probability_max": 0.0},
        (0.1, 0.999, None),
    ),
    (
        "particles",
        {
            "particles_enabled": True,
            "particles_density_min": 150,
            "particles_density_max": 150,
            "particles_size_min": 4,
            "particles_size_max": 4,
            "particles_opacity_min": 1.0,
            "particles_opacity_max": 1.0,
        },
        {},
        (0.05, 0.9999, None),
    ),
    (
        "dilate",
        {
            "dilate_probability_min": 1.0,
            "dilate_probability_max": 1.0,
            "dilate_threshold_min": 80,
            "dilate_threshold_max": 80,
        },
        {"dilate_probability_min": 0.0, "dilate_probability_max": 0.0},
        (0.5, 0.999, None),
    ),
    (
        "erode",
        {
            "erode_probability_min": 1.0,
            "erode_probability_max": 1.0,
            "erode_threshold_min": 160,
            "erode_threshold_max": 160,
        },
        {"erode_probability_min": 0.0, "erode_probability_max": 0.0},
        (0.5, 0.999, None),
    ),
    (
        "edge_detect",
        {"edge_detect_enabled": True},
        {},
        (5.0, 0.99, None),
    ),
    (
        "dct_perturb",
        {
            "dct_perturb_channel_skip_min": 0.0,
            "dct_perturb_channel_skip_max": 0.0,
            "dct_perturb_strength_min": 0.3,
            "dct_perturb_strength_max": 0.3,
            "dct_perturb_freq_threshold_min": 0.3,
            "dct_perturb_freq_threshold_max": 0.3,
        },
        {"dct_perturb_channel_skip_min": 1.0, "dct_perturb_channel_skip_max": 1.0},
        (0.05, 0.995, None),
    ),
]


@pytest.mark.parametrize(("name", "params", "neutral", "bounds"), WAVE_CASES)
def test_each_texture_effect_renders_an_active_measurable_change(
    name: str,
    params: dict[str, Any],
    neutral: dict[str, Any],
    bounds: tuple[float | None, float, float | None],
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Every active effect differs measurably from its source and neutral variant."""
    profile = register_effect(monkeypatch, name, params)
    neutral_profile = register_effect(
        monkeypatch,
        name,
        neutral,
        profile_id=f"test/wave-{name}-neutral",
    )
    output = tmp_path / f"{name}.mp4"
    result = tmp_path / f"{name}.json"
    neutral_output = tmp_path / f"{name}-neutral.mp4"
    neutral_result = tmp_path / f"{name}-neutral.json"

    assert render(synthetic_source, output, result, profile) == 0
    assert render(synthetic_source, neutral_output, neutral_result, neutral_profile) == 0
    payload = read_result(result)
    neutral_payload = read_result(neutral_result)

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    assert payload["effects"][0]["name"] == name
    assert payload["effects"][0]["applied"] is True
    assert payload["effects"][0]["reason"] is None
    assert payload["output_sha256"] != payload["source_sha256"]
    assert payload["output_sha256"] != neutral_payload["output_sha256"]
    assert_measurable_change(synthetic_source, output, neutral_output, bounds, ffmpeg_path)
