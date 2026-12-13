"""Integration tests for texture-wave composition, determinism and skips."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_assertions import assert_render_contract
from tests.integration.render.wave_helpers import (
    read_result,
    register_chain,
    register_effect,
    render,
)

pytestmark = pytest.mark.integration

CHAIN_EFFECTS: list[tuple[str, dict[str, Any]]] = [
    (
        "dct_perturb",
        {
            "dct_perturb_channel_skip_min": 0.0,
            "dct_perturb_channel_skip_max": 0.0,
        },
    ),
    ("noise_main", {"noise_main_min": 12, "noise_main_max": 12}),
    ("noise_dust", {"noise_dust_probability_min": 1.0, "noise_dust_probability_max": 1.0}),
    ("noise_grain", {"noise_grain_probability_min": 1.0, "noise_grain_probability_max": 1.0}),
    ("unsharp", {"unsharp_min": 0.6, "unsharp_max": 0.6}),
    (
        "pixel_perturb",
        {
            "pixel_perturb_probability_min": 1.0,
            "pixel_perturb_probability_max": 1.0,
        },
    ),
    (
        "particles",
        {"particles_enabled": True, "particles_density_min": 90, "particles_density_max": 90},
    ),
    ("dilate", {"dilate_probability_min": 1.0, "dilate_probability_max": 1.0}),
    ("erode", {"erode_probability_min": 1.0, "erode_probability_max": 1.0}),
    ("edge_detect", {"edge_detect_enabled": True}),
]


def test_texture_wave_chain_keeps_frame_count_fps_and_audio(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Every wave effect in one chain keeps the source timeline and audio."""
    profile = register_chain(monkeypatch, CHAIN_EFFECTS)
    output = tmp_path / "chain.mp4"
    result = tmp_path / "chain.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)
    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)

    assert [effect["name"] for effect in payload["effects"]] == [name for name, _ in CHAIN_EFFECTS]
    assert all(effect["applied"] is True for effect in payload["effects"])


def test_texture_wave_is_reproducible_and_attempt_sensitive(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Seeded noise, pixel hash, particles and morphology replay bytes exactly."""
    profile = register_chain(
        monkeypatch,
        [
            ("noise_main", {"noise_main_min": 30, "noise_main_max": 30}),
            (
                "pixel_perturb",
                {
                    "pixel_perturb_probability_min": 1.0,
                    "pixel_perturb_probability_max": 1.0,
                },
            ),
            ("particles", {"particles_enabled": True}),
            ("dilate", {"dilate_probability_min": 1.0, "dilate_probability_max": 1.0}),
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


def test_default_off_effects_are_explicit_noops(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Particles and edge detection stay out of every default recipe."""
    profile = register_chain(monkeypatch, [("particles", {}), ("edge_detect", {})])
    output = tmp_path / "defaults.mp4"
    result = tmp_path / "defaults.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)

    assert payload["status"] == "completed"
    assert [
        (effect["name"], effect["applied"], effect["reason"]) for effect in payload["effects"]
    ] == [
        ("particles", False, "disabled_by_default"),
        ("edge_detect", False, "disabled_by_default"),
    ]


def test_probability_and_channel_skips_are_explicit_noops(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every skip branch records its stable reason and keeps the source intact."""
    profile = register_chain(
        monkeypatch,
        [
            (
                "dct_perturb",
                {
                    "dct_perturb_channel_skip_min": 1.0,
                    "dct_perturb_channel_skip_max": 1.0,
                },
            ),
            ("noise_dust", {"noise_dust_probability_min": 0.0, "noise_dust_probability_max": 0.0}),
            (
                "pixel_perturb",
                {
                    "pixel_perturb_probability_min": 0.0,
                    "pixel_perturb_probability_max": 0.0,
                },
            ),
            ("dilate", {"dilate_probability_min": 0.0, "dilate_probability_max": 0.0}),
        ],
    )
    output = tmp_path / "skips.mp4"
    result = tmp_path / "skips.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)

    assert payload["status"] == "completed"
    assert [(effect["applied"], effect["reason"]) for effect in payload["effects"]] == [
        (False, "channel_skip"),
        (False, "probability_skip"),
        (False, "probability_skip"),
        (False, "probability_skip"),
    ]


@pytest.mark.parametrize(
    ("skip", "applied", "reason"),
    [
        (0.0, True, None),
        (1.0, False, "channel_skip"),
    ],
)
def test_dct_perturb_normalizes_an_odd_source(
    odd_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
    skip: float,
    applied: bool,
    reason: str | None,
) -> None:
    """Active and skipped DCT both turn a 321x240 source into 320x240."""
    profile = register_effect(
        monkeypatch,
        "dct_perturb",
        {
            "dct_perturb_channel_skip_min": skip,
            "dct_perturb_channel_skip_max": skip,
        },
        profile_id=f"test/dct-odd-{skip}",
    )
    output = tmp_path / f"odd-{skip}.mp4"
    result = tmp_path / f"odd-{skip}.json"

    assert render(odd_source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(
        payload,
        odd_source,
        output,
        ffmpeg_path,
        expected_size=(320, 240),
    )
    effect = payload["effects"][0]
    assert effect["name"] == "dct_perturb"
    assert effect["applied"] is applied
    assert effect["reason"] == reason


@pytest.mark.parametrize(
    ("fixture", "size"),
    [
        ("hd_source", (1920, 1080)),
        ("one_block_source", (8, 8)),
    ],
)
def test_dct_perturb_keeps_block_aligned_geometry(
    fixture: str,
    size: tuple[int, int],
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A 1080p frame and a single 8x8 block both render unchanged."""
    source = request.getfixturevalue(fixture)
    profile = register_effect(
        monkeypatch,
        "dct_perturb",
        {
            "dct_perturb_channel_skip_min": 0.0,
            "dct_perturb_channel_skip_max": 0.0,
        },
        profile_id=f"test/dct-block-{fixture}",
    )
    output = tmp_path / f"{fixture}.mp4"
    result = tmp_path / f"{fixture}.json"

    assert render(source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, source, output, ffmpeg_path, expected_size=size)
    entries = [(effect["applied"], effect["reason"]) for effect in payload["effects"]]
    assert entries == [(True, None)]


@pytest.mark.parametrize("fixture", ["full_range_source", "ten_bit_source"])
def test_dct_perturb_skip_keeps_the_color_contract(
    fixture: str,
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A skipped full-range or 10-bit source is still converted to BT.709/tv."""
    source = request.getfixturevalue(fixture)
    profile = register_effect(
        monkeypatch,
        "dct_perturb",
        {
            "dct_perturb_channel_skip_min": 1.0,
            "dct_perturb_channel_skip_max": 1.0,
        },
        profile_id=f"test/dct-skip-color-{fixture}",
    )
    output = tmp_path / f"{fixture}-skip.mp4"
    result = tmp_path / f"{fixture}-skip.json"

    assert render(source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, source, output, ffmpeg_path)
    assert (
        "scale=in_color_matrix=bt709:out_color_matrix=bt709:in_range=pc:out_range=tv"
        in payload["filter_complex"]
    )
    effect = payload["effects"][0]
    assert effect["name"] == "dct_perturb"
    assert effect["applied"] is False
    assert effect["reason"] == "channel_skip"
