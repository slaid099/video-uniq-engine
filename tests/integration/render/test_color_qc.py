"""Integration tests for color QC: canonical contract, skips and desaturation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_helpers import (
    qcheck,
    read_result,
    register_effect,
    render,
)

from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("fixture", ["full_range_source", "ten_bit_source"])
def test_noncanonical_sources_render_to_yuv420p_tv_bt709(
    fixture: str,
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Full-range and 10-bit inputs are documented conversions, not surprises."""
    source = request.getfixturevalue(fixture)
    source_info = probe_media(source)
    profile = register_effect(
        monkeypatch,
        "brightness",
        {"brightness_min": 1.1, "brightness_max": 1.1},
    )
    output = tmp_path / f"{fixture}.mp4"
    result = tmp_path / f"{fixture}.json"

    assert source_info.pix_fmt in {"yuvj420p", "yuv420p10le"}
    assert source_info.color_range == "pc"
    assert render(source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert (rendered.pix_fmt, rendered.color_range, rendered.colorspace) == (
        "yuv420p",
        "tv",
        "bt709",
    )
    for check_name in ("pixel_format", "color_range", "colorspace"):
        assert qcheck(payload, check_name)["status"] == "pass", check_name
    assert qcheck(payload, "video_decode")["status"] == "pass"
    assert "scale=in_color_matrix=bt709:out_color_matrix=bt709" in payload["filter_complex"]


def test_untagged_source_is_pinned_to_the_canonical_contract(
    untagged_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FFmpeg must not infer a different matrix or range for untagged input."""
    profile = register_effect(
        monkeypatch,
        "brightness",
        {"brightness_min": 1.1, "brightness_max": 1.1},
    )
    output = tmp_path / "untagged.mp4"
    result = tmp_path / "untagged.json"

    assert render(untagged_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["filter_complex"].startswith(
        "[0:v:0]scale=in_color_matrix=bt709:out_color_matrix=bt709:"
        "in_range=tv:out_range=tv,format=yuv420p,eq="
    )
    assert (rendered.pix_fmt, rendered.color_range, rendered.colorspace) == (
        "yuv420p",
        "tv",
        "bt709",
    )


def test_pal_bt470bg_source_uses_a_scale_supported_matrix(
    pal_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """BT.470BG must not reach scale as a name FFmpeg 7 rejects."""
    source_info = probe_media(pal_source)
    profile = register_effect(
        monkeypatch,
        "brightness",
        {"brightness_min": 1.1, "brightness_max": 1.1},
    )
    output = tmp_path / "pal.mp4"
    result = tmp_path / "pal.json"

    assert source_info.colorspace == "bt470bg"
    assert render(pal_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert "scale=in_color_matrix=smpte170m:out_color_matrix=bt709:" in payload["filter_complex"]
    assert (rendered.pix_fmt, rendered.color_range, rendered.colorspace) == (
        "yuv420p",
        "tv",
        "bt709",
    )


def test_desaturation_does_not_fail_uniform_frames(
    green_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An active color effect may legitimately turn a scene gray."""
    profile = register_effect(
        monkeypatch,
        "saturation",
        {"saturation_min": 0.0, "saturation_max": 0.0},
    )
    output = tmp_path / "desaturated.mp4"
    result = tmp_path / "desaturated.json"

    assert render(green_source, output, result, profile) == 0
    payload = read_result(result)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["applied"] is True
    assert qcheck(payload, "uniform_frames")["status"] == "pass"


def test_lut3d_skip_is_explicit_and_render_still_completes(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A channel skip is manifest data, not a silent passthrough."""
    profile = register_effect(
        monkeypatch,
        "lut3d",
        {"lut3d_channel_skip_min": 1.0, "lut3d_channel_skip_max": 1.0},
    )
    output = tmp_path / "lut-skip.mp4"
    result = tmp_path / "lut-skip.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "lut3d_skipped"
    assert payload["filter_complex"] == "[0:v:0]null[vout];[0:a:0]anull[aout]"
    assert "lut3d=" not in payload["filter_complex"]
    assert qcheck(payload, "pixel_format")["status"] == "pass"
    assert qcheck(payload, "color_range")["status"] == "pass"
    assert qcheck(payload, "colorspace")["status"] == "pass"


def test_missing_profile_lut_is_explicit(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing named LUT surfaces as a machine-readable reason."""
    profile = register_effect(
        monkeypatch,
        "lut3d",
        {
            "lut3d_file": "missing.cube",
            "lut3d_channel_skip_min": 0.0,
            "lut3d_channel_skip_max": 0.0,
        },
    )
    output = tmp_path / "lut-missing.mp4"
    result = tmp_path / "lut-missing.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "lut_missing"


def test_empty_lut_pool_is_explicit(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty packaged pool skips deterministically with a reason."""
    empty_pool = tmp_path / "luts"
    empty_pool.mkdir()
    monkeypatch.setattr("video_uniq_engine.effects.lut3d.LUT_ROOT", empty_pool)
    profile = register_effect(
        monkeypatch,
        "lut3d",
        {"lut3d_channel_skip_min": 0.0, "lut3d_channel_skip_max": 0.0},
    )
    output = tmp_path / "lut-empty.mp4"
    result = tmp_path / "lut-empty.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "lut_pool_empty"


def test_color_profile_keeps_audio_and_geometry(
    silent_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Color work on a silent clip neither invents nor drops streams."""
    source_info = probe_media(silent_source)
    profile = register_effect(
        monkeypatch,
        "hue_shift",
        {"hue_shift_min": 20.0, "hue_shift_max": 20.0},
    )
    output = tmp_path / "silent-color.mp4"
    result = tmp_path / "silent-color.json"

    assert render(silent_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert source_info.audio_streams == 0
    assert rendered.audio_streams == 0
    assert rendered.width == source_info.width
    assert rendered.height == source_info.height
    assert payload["effects"][0]["applied"] is True


def test_manifest_keeps_typed_params_and_resolved_draws(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The manifest records both the profile range and the resolved value."""
    profile = register_effect(
        monkeypatch,
        "gamma_rgb",
        {"gamma_rgb_min": 0.9, "gamma_rgb_max": 1.4},
    )
    output = tmp_path / "gamma-rgb.mp4"
    result = tmp_path / "gamma-rgb.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)
    params: dict[str, Any] = payload["effects"][0]["params"]

    assert params["gamma_rgb_min"] == 0.9
    assert params["gamma_rgb_max"] == 1.4
    for key in ("gamma_r", "gamma_g", "gamma_b"):
        assert 0.9 <= params[key] <= 1.4
    assert payload["filter_complex"].count("eq=") == 1
    assert "gamma_r=" in payload["filter_complex"]
