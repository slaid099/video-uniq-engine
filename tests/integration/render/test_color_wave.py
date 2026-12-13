"""Integration tests for the color effect wave and its render contract."""

from __future__ import annotations

import re
import statistics
import subprocess
from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_helpers import (
    qcheck,
    read_result,
    register_chain,
    register_effect,
    render,
)

from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration

# Each case pairs deliberately strong parameters with a neutral (or skipped)
# variant of the same effect. The rendered output must differ numerically from
# both the source and the neutral variant, which proves the effect is wired
# into the production graph. The last tuple is (minimum summed Y/U/V delta,
# maximum SSIM) measured on FFmpeg 7 and 8; bounds are used instead of exact
# encoder fingerprints because libx264 and source generation differ between
# builds. Exact filter strings, drawn values and RNG order are pinned by the
# unit tests, where no encoder is involved.
COLOR_CASES: list[tuple[str, dict[str, Any], dict[str, Any], tuple[float, float]]] = [
    (
        "brightness",
        {"brightness_min": 1.15, "brightness_max": 1.15},
        {"brightness_min": 1.0, "brightness_max": 1.0},
        (5.0, 0.99),
    ),
    (
        "contrast",
        {"contrast_min": 1.25, "contrast_max": 1.25},
        {"contrast_min": 1.0, "contrast_max": 1.0},
        (1.0, 0.99),
    ),
    (
        "saturation",
        {"saturation_min": 1.5, "saturation_max": 1.5},
        {"saturation_min": 1.0, "saturation_max": 1.0},
        (0.2, 0.99),
    ),
    (
        "gamma",
        {"gamma_min": 1.3, "gamma_max": 1.3},
        {"gamma_min": 1.0, "gamma_max": 1.0},
        (5.0, 0.99),
    ),
    (
        "gamma_rgb",
        {"gamma_rgb_min": 1.1, "gamma_rgb_max": 1.1},
        {"gamma_rgb_min": 1.0, "gamma_rgb_max": 1.0},
        (2.0, 0.999),
    ),
    (
        "hue_shift",
        {"hue_shift_min": 30.0, "hue_shift_max": 30.0},
        {"hue_shift_min": 0.0, "hue_shift_max": 0.0},
        (0.3, 0.99),
    ),
    (
        "hue_saturation",
        {"hue_saturation_min": 1.5, "hue_saturation_max": 1.5},
        {"hue_saturation_min": 1.0, "hue_saturation_max": 1.0},
        (0.2, 0.99),
    ),
    (
        "curves",
        {"curves_probability_min": 1.0, "curves_probability_max": 1.0},
        {"curves_probability_min": 0.0, "curves_probability_max": 0.0},
        (0.3, 0.999),
    ),
    (
        "colorbalance_shadows",
        {"colorbalance_shadows_min": 0.2, "colorbalance_shadows_max": 0.2},
        {"colorbalance_shadows_min": 0.0, "colorbalance_shadows_max": 0.0},
        (0.3, 0.999),
    ),
    (
        "colorbalance_midtones",
        {"colorbalance_midtones_min": -0.2, "colorbalance_midtones_max": -0.2},
        {"colorbalance_midtones_min": 0.0, "colorbalance_midtones_max": 0.0},
        (0.3, 0.999),
    ),
    (
        "lut3d",
        {
            "lut3d_file": "cinematic.cube",
            "lut3d_channel_skip_min": 0.0,
            "lut3d_channel_skip_max": 0.0,
            "lut3d_opacity_min": 1.0,
            "lut3d_opacity_max": 1.0,
        },
        {"lut3d_channel_skip_min": 1.0, "lut3d_channel_skip_max": 1.0},
        (0.3, 0.999),
    ),
]


def _signalstats(path: Path, ffmpeg: str) -> tuple[float, float, float]:
    """Return mean YAVG, UAVG and VAVG over every decoded frame."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-vf",
            "signalstats,metadata=print:file=-",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    values: dict[str, list[float]] = {"YAVG": [], "UAVG": [], "VAVG": []}
    for line in completed.stdout.splitlines():
        for key, samples in values.items():
            prefix = f"lavfi.signalstats.{key}="
            if line.startswith(prefix):
                samples.append(float(line[len(prefix) :]))
    if not all(values.values()):
        raise AssertionError("signalstats returned no frames")
    return tuple(statistics.fmean(values[key]) for key in ("YAVG", "UAVG", "VAVG"))  # type: ignore[return-value]


def _ssim(source: Path, output: Path, ffmpeg: str) -> float:
    """Return FFmpeg's overall SSIM between source and output."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-i",
            str(source),
            "-i",
            str(output),
            "-lavfi",
            "ssim",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    match = re.search(r"All:([0-9.]+)", completed.stderr)
    if match is None:
        raise AssertionError("SSIM output is missing the All value")
    return float(match.group(1))


@pytest.mark.parametrize(("name", "params", "neutral", "bounds"), COLOR_CASES)
def test_each_color_effect_renders_an_active_measurable_change(
    name: str,
    params: dict[str, Any],
    neutral: dict[str, Any],
    bounds: tuple[float, float],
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
    source_info = probe_media(synthetic_source)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["name"] == name
    assert payload["effects"][0]["applied"] is True
    assert payload["effects"][0]["reason"] is None
    assert rendered.width == source_info.width
    assert rendered.height == source_info.height
    assert rendered.video_streams == 1 and rendered.audio_streams == 1
    assert payload["duration_after"] == pytest.approx(payload["duration_before"], abs=0.15)
    assert (rendered.pix_fmt, rendered.color_range, rendered.colorspace) == (
        "yuv420p",
        "tv",
        "bt709",
    )
    for check_name in ("pixel_format", "color_range", "colorspace"):
        assert qcheck(payload, check_name)["status"] == "pass", check_name

    source_stats = _signalstats(synthetic_source, ffmpeg_path)
    active_stats = _signalstats(output, ffmpeg_path)
    neutral_stats = _signalstats(neutral_output, ffmpeg_path)
    min_delta, max_ssim = bounds
    source_delta = sum(abs(a - b) for a, b in zip(active_stats, source_stats, strict=True))
    neutral_delta = sum(abs(a - b) for a, b in zip(active_stats, neutral_stats, strict=True))
    assert source_delta > min_delta
    assert neutral_delta > 0.05
    assert _ssim(synthetic_source, output, ffmpeg_path) < max_ssim
    assert _ssim(neutral_output, output, ffmpeg_path) < 0.999
    assert payload["output_sha256"] != payload["source_sha256"]
    assert payload["output_sha256"] != neutral_payload["output_sha256"]


def test_color_chain_merges_eq_and_keeps_lut_opacity(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Brightness, gamma_rgb and lut3d produce one eq and one LUT subgraph."""
    profile = register_chain(
        monkeypatch,
        [
            ("brightness", {"brightness_min": 1.1, "brightness_max": 1.1}),
            ("gamma_rgb", {"gamma_rgb_min": 1.05, "gamma_rgb_max": 1.05}),
            (
                "lut3d",
                {
                    "lut3d_file": "cinematic.cube",
                    "lut3d_channel_skip_min": 0.0,
                    "lut3d_channel_skip_max": 0.0,
                    "lut3d_opacity_min": 0.25,
                    "lut3d_opacity_max": 0.25,
                },
            ),
        ],
    )
    output = tmp_path / "chain.mp4"
    result = tmp_path / "chain.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)
    graph = payload["filter_complex"]

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert graph.count("eq=") == 1
    assert "brightness=0.100000" in graph
    assert "gamma_r=1.050000" in graph
    assert "lut3d=file=" in graph
    assert "blend=all_mode=normal:all_opacity=0.250000" in graph
    assert [effect["name"] for effect in payload["effects"]] == [
        "brightness",
        "gamma_rgb",
        "lut3d",
    ]
    assert all(effect["applied"] is True for effect in payload["effects"])
    assert payload["effects"][1]["params"]["gamma_r"] == pytest.approx(1.05)


def test_color_graph_is_reproducible_and_attempt_sensitive(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same attempt replays bytes; another attempt changes the active draws."""
    profile = register_chain(
        monkeypatch,
        [
            ("brightness", {}),
            ("gamma_rgb", {}),
        ],
    )
    first_output = tmp_path / "attempt-1.mp4"
    first_result = tmp_path / "attempt-1.json"
    second_output = tmp_path / "attempt-1-again.mp4"
    second_result = tmp_path / "attempt-1-again.json"
    other_output = tmp_path / "attempt-2.mp4"
    other_result = tmp_path / "attempt-2.json"

    assert render(synthetic_source, first_output, first_result, profile, attempt=1) == 0
    assert render(synthetic_source, second_output, second_result, profile, attempt=1) == 0
    assert render(synthetic_source, other_output, other_result, profile, attempt=2) == 0
    first = read_result(first_result)
    second = read_result(second_result)
    other = read_result(other_result)

    assert first["filter_complex"] == second["filter_complex"]
    assert first["output_sha256"] == second["output_sha256"]
    assert first["filter_complex"] != other["filter_complex"]
    assert first["output_sha256"] != other["output_sha256"]
    first_brightness = first["effects"][0]["params"]["brightness"]
    other_brightness = other["effects"][0]["params"]["brightness"]
    assert first_brightness != other_brightness


@pytest.mark.parametrize("fixture", ["tiny_source", "silent_source", "short_source"])
def test_color_effect_survives_edge_sources(
    fixture: str,
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Small frames, missing audio and sub-second clips still render."""
    source = request.getfixturevalue(fixture)
    profile = register_effect(
        monkeypatch,
        "brightness",
        {"brightness_min": 1.1, "brightness_max": 1.1},
    )
    output = tmp_path / f"{fixture}.mp4"
    result = tmp_path / f"{fixture}.json"

    assert render(source, output, result, profile) == 0
    payload = read_result(result)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["applied"] is True
