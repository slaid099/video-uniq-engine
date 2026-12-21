"""Shared helpers for the geometry-wave integration tests."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from video_uniq_engine.cli import main
from video_uniq_engine.render.profiles import PROFILE_REGISTRY, Profile, build_profile
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.utils.ffmpeg import probe_media

__all__ = [
    "EFFECT_PARAMS",
    "SMALL_CASES",
    "corner_green",
    "qcheck",
    "read_result",
    "register_chain",
    "register_effect",
    "render",
]

EFFECT_PARAMS: list[tuple[str, dict[str, Any]]] = [
    ("rotate", {}),
    ("crop", {}),
    ("pad", {}),
    ("aspect_ratio_fill", {"target_width": 360, "target_height": 360}),
    ("crop_zoom", {}),
    ("vignette", {"vignette_probability_min": 1.0, "vignette_probability_max": 1.0}),
    ("zoom_breathing", {}),
    ("camera_jitter", {}),
    ("rotation_wobble", {}),
    ("random_zoom_jumps", {}),
    ("gate_weave", {"gate_weave_probability_min": 1.0, "gate_weave_probability_max": 1.0}),
    (
        "brightness_flicker",
        {"brightness_flicker_probability_min": 1.0, "brightness_flicker_probability_max": 1.0},
    ),
]

SMALL_CASES: list[tuple[str, str, dict[str, Any]]] = [
    ("crop", "tiny_source", {}),
    ("crop_zoom", "tiny_source", {}),
    ("rotate", "tiny_source", {}),
    ("zoom_breathing", "tiny_source", {}),
    ("camera_jitter", "tiny_source", {}),
    ("gate_weave", "tiny_source", {}),
    ("rotation_wobble", "small_source", {}),
    ("aspect_ratio_fill", "small_source", {"target_width": 16, "target_height": 16}),
    ("crop", "vertical_green_source", {}),
    ("pad", "vertical_green_source", {}),
]


def register_effect(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    params: dict[str, Any] | None = None,
    *,
    profile_id: str | None = None,
) -> Profile:
    """Register a one-effect profile and return it."""
    profile = build_profile(
        profile_id or f"test/wave-{name}",
        (ProfileEffect(name=name, params=params or {}),),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
    return profile


def register_chain(
    monkeypatch: pytest.MonkeyPatch,
    effects: list[tuple[str, dict[str, Any]]],
) -> Profile:
    """Register a multi-effect profile in the given order."""
    profile = build_profile(
        "test/chain-" + "-".join(name for name, _ in effects),
        tuple(ProfileEffect(name=name, params=params) for name, params in effects),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
    return profile


def render(
    source: Path,
    output: Path,
    result: Path,
    profile: Profile,
    *,
    attempt: int = 1,
    seed: int | None = None,
    overlay_manifest: Path | None = None,
) -> int:
    """Run the production CLI contract in-process."""
    args = [
        "render",
        "--input",
        str(source),
        "--output",
        str(output),
        "--profile",
        profile.id,
        "--copy-index",
        "3",
        "--attempt",
        str(attempt),
        "--result",
        str(result),
    ]
    if seed is not None:
        args.extend(["--seed", str(seed)])
    if overlay_manifest is not None:
        args.extend(["--overlay-manifest", str(overlay_manifest)])
    return main(args)


def read_result(path: Path) -> dict[str, Any]:
    """Read a result document."""
    return json.loads(path.read_text(encoding="utf-8"))


def qcheck(payload: dict[str, Any], name: str) -> dict[str, Any]:
    """Return one named QC check."""
    return next(check for check in payload["qc"]["checks"] if check["name"] == name)


def corner_green(path: Path, ffmpeg: str) -> list[float]:
    """Return the lowest mean green of the four corners over every frame."""
    rendered = probe_media(path)
    completed = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        check=True,
        capture_output=True,
    )
    frame_bytes = rendered.height * rendered.width * 3
    if not completed.stdout or len(completed.stdout) % frame_bytes != 0:
        raise AssertionError("unexpected raw video size")
    pixels = np.frombuffer(completed.stdout, dtype=np.uint8).reshape(
        -1,
        rendered.height,
        rendered.width,
        3,
    )
    corners = (
        pixels[:, :4, :4],
        pixels[:, :4, -4:],
        pixels[:, -4:, :4],
        pixels[:, -4:, -4:],
    )
    return [float(corner[..., 1].mean(axis=(1, 2)).min()) for corner in corners]
