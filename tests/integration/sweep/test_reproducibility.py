"""Reproducibility of the request tuple, graph, params and manifest."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_helpers import read_result, register_chain, render

from video_uniq_engine.render.profiles import Profile

pytestmark = pytest.mark.integration


def _manifest(payload: dict[str, Any]) -> dict[str, Any]:
    """Return deterministic fields, excluding timings and per-run paths."""
    excluded = {"timings_ms", "output_path", "repeat_command"}
    return {key: value for key, value in payload.items() if key not in excluded}


def test_same_request_tuple_replays_the_manifest_and_output(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same profile, source hash, copy index and attempt replay exactly."""
    profile = register_chain(
        monkeypatch,
        [
            ("noise_main", {"noise_main_min": 20, "noise_main_max": 40}),
            ("brightness", {"brightness_min": 0.8, "brightness_max": 1.2}),
            (
                "pixel_perturb",
                {
                    "pixel_perturb_probability_min": 1.0,
                    "pixel_perturb_probability_max": 1.0,
                },
            ),
        ],
    )
    first = _render_attempt(synthetic_source, tmp_path, profile, attempt=1, stem="first")
    second = _render_attempt(synthetic_source, tmp_path, profile, attempt=1, stem="second")
    other = _render_attempt(synthetic_source, tmp_path, profile, attempt=2, stem="third")

    assert first["source_sha256"] == second["source_sha256"]
    assert first["copy_index"] == second["copy_index"] == 3
    assert first["attempt"] == second["attempt"] == 1
    assert first["recipe_version"] == second["recipe_version"] == profile.recipe_version
    assert first["seed"] == second["seed"]
    assert first["filter_complex"] == second["filter_complex"]
    assert first["params"] == second["params"]
    assert first["effects"] == second["effects"]
    assert _manifest(first) == _manifest(second)
    assert first["output_sha256"] == second["output_sha256"]
    assert first["seed"] != other["seed"]
    assert first["params"] != other["params"]
    assert first["filter_complex"] != other["filter_complex"]
    assert first["output_sha256"] != other["output_sha256"]


def _render_attempt(
    source: Path,
    tmp_path: Path,
    profile: Profile,
    *,
    attempt: int,
    stem: str,
) -> dict[str, Any]:
    """Render one attempt and return its result document."""
    output = tmp_path / f"{stem}.mp4"
    result = tmp_path / f"{stem}.json"
    assert render(source, output, result, profile, attempt=attempt) == 0
    return read_result(result)
