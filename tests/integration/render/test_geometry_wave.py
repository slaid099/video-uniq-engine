"""Integration tests for the geometry effect wave and its render contract."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_helpers import (
    EFFECT_PARAMS,
    SMALL_CASES,
    corner_green,
    qcheck,
    read_result,
    register_effect,
    render,
)

from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(("name", "params"), EFFECT_PARAMS)
def test_each_geometry_effect_renders_and_passes_qc(
    name: str,
    params: dict[str, Any],
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every effect in the wave completes with an even output frame."""
    profile = register_effect(monkeypatch, name, params)
    output = tmp_path / f"{name}.mp4"
    result = tmp_path / f"{name}.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["effects"][0]["name"] == name
    assert payload["effects"][0]["applied"] is True
    assert rendered.width % 2 == 0 and rendered.height % 2 == 0
    assert rendered.video_streams == 1 and rendered.audio_streams == 1
    assert payload["output_sha256"] != payload["source_sha256"]
    assert payload["duration_after"] == pytest.approx(payload["duration_before"], abs=0.15)
    assert qcheck(payload, "frame_size")["status"] == "pass"
    expected = params.get("target_width", rendered.width)
    assert rendered.width == expected
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_aspect_ratio_fill_uses_the_explicit_target_geometry(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit target changes geometry through cover/contain composition."""
    profile = register_effect(
        monkeypatch,
        "aspect_ratio_fill",
        {"target_width": 360, "target_height": 240},
    )
    output = tmp_path / "aspect.mp4"
    result = tmp_path / "aspect.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert (rendered.width, rendered.height) == (360, 240)
    assert qcheck(payload, "frame_size")["status"] == "pass"


@pytest.mark.parametrize(("name", "fixture", "params"), SMALL_CASES)
def test_small_frames_do_not_break_geometry_effects(
    name: str,
    fixture: str,
    params: dict[str, Any],
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """4x4 and 16x16 frames render instead of failing on invalid crops."""
    source = request.getfixturevalue(fixture)
    profile = register_effect(monkeypatch, name, params)
    output = tmp_path / f"small-{name}.mp4"
    result = tmp_path / f"small-{name}.json"

    assert render(source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert rendered.width % 2 == 0 and rendered.height % 2 == 0


@pytest.mark.parametrize(
    ("name", "params"),
    [
        ("crop", {}),
        ("crop_zoom", {}),
        ("pad", {}),
        ("aspect_ratio_fill", {"target_width": 320, "target_height": 320}),
    ],
)
def test_odd_source_is_safe_for_the_crop_family(
    name: str,
    params: dict[str, Any],
    odd_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An odd 321x240 source renders without EINVAL and stays even."""
    profile = register_effect(monkeypatch, name, params)
    output = tmp_path / f"odd-{name}.mp4"
    result = tmp_path / f"odd-{name}.json"

    assert render(odd_source, output, result, profile) == 0
    rendered = probe_media(output)

    assert read_result(result)["status"] == "completed"
    assert rendered.width % 2 == 0 and rendered.height % 2 == 0


def test_odd_source_is_normalized_by_a_geometry_effect(
    odd_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 321x240 source renders as 320x240 through a geometry profile."""
    profile = register_effect(monkeypatch, "rotate")
    output = tmp_path / "odd-rotate.mp4"
    result = tmp_path / "odd-rotate.json"

    assert render(odd_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert (rendered.width, rendered.height) == (320, 240)
    assert qcheck(payload, "frame_size")["status"] == "pass"


def test_odd_source_is_normalized_by_the_micro_cuts_prepass(
    odd_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A skipped micro-cut pre-pass still normalizes the odd source frame."""
    profile = register_effect(monkeypatch, "micro_cuts")
    output = tmp_path / "odd-micro.mp4"
    result = tmp_path / "odd-micro.json"

    assert render(odd_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert (rendered.width, rendered.height) == (320, 240)


def test_zero_degree_rotate_normalizes_an_odd_source(
    odd_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A zero-degree rotation still crops an odd frame to the planned even size."""
    profile = register_effect(
        monkeypatch,
        "rotate",
        {"rotate_min": 0.0, "rotate_max": 0.0},
    )
    output = tmp_path / "odd-rotate-zero.mp4"
    result = tmp_path / "odd-rotate-zero.json"

    assert render(odd_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert (rendered.width, rendered.height) == (320, 240)
    assert qcheck(payload, "frame_size")["status"] == "pass"


@pytest.mark.parametrize(
    "name",
    ["random_zoom_jumps", "gate_weave", "brightness_flicker", "micro_cuts"],
)
def test_short_sources_keep_effects_inactive(
    name: str,
    short_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Donor duration guards turn the effect into a passthrough, not a failure."""
    profile = register_effect(monkeypatch, name)
    output = tmp_path / f"short-{name}.mp4"
    result = tmp_path / f"short-{name}.json"

    assert render(short_source, output, result, profile) == 0
    payload = read_result(result)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["filter_complex"] == "[0:v:0]null[vout];[0:a:0]anull[aout]"
    assert payload["effects"][0]["applied"] is True


def test_geometry_plan_is_reproducible_and_attempt_sensitive(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same attempt renders identical bytes; another attempt changes them."""
    profile = register_effect(monkeypatch, "rotate")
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


@pytest.mark.parametrize(
    ("name", "fixture", "params"),
    [
        ("rotate", "green_source", {}),
        ("rotation_wobble", "green_source", {}),
        ("rotate", "vertical_green_source", {}),
        ("rotation_wobble", "vertical_green_source", {}),
        ("rotate", "green_source", {"rotate_min": 95.0, "rotate_max": 95.0}),
        ("rotate", "green_source", {"rotate_min": 120.0, "rotate_max": 120.0}),
        ("rotate", "green_source", {"rotate_min": 180.0, "rotate_max": 180.0}),
        ("rotate", "vertical_green_source", {"rotate_min": 120.0, "rotate_max": 120.0}),
        ("rotate", "vertical_green_source", {"rotate_min": 180.0, "rotate_max": 180.0}),
    ],
)
def test_rotation_effects_do_not_expose_empty_corners(
    name: str,
    fixture: str,
    params: dict[str, Any],
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A uniform green source stays green in every corner after rotation."""
    source = request.getfixturevalue(fixture)
    profile = register_effect(monkeypatch, name, params)
    output = tmp_path / f"{name}-{fixture}-{params.get('rotate_min', 'default')}-corners.mp4"
    result = tmp_path / f"{name}-{fixture}-{params.get('rotate_min', 'default')}-corners.json"

    assert render(source, output, result, profile) == 0
    payload = read_result(result)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert all(value > 60.0 for value in corner_green(output, ffmpeg_path))
