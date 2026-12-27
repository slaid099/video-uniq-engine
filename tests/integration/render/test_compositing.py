"""Integration tests for the compositing effect wave."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from tests.integration.render.wave_assertions import (
    assert_measurable_change,
    assert_render_contract,
    pixel_delta,
)
from tests.integration.render.wave_helpers import (
    read_result,
    register_chain,
    register_effect,
    render,
)

from video_uniq_engine.cli import main as cli_main
from video_uniq_engine.effects.config import ASSET_ROOTS_ENV
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render import ffmpeg_cmd
from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration

_MEASURABLE = (None, 0.5)


def _asset(
    ffmpeg: str,
    path: Path,
    *,
    color: str,
    duration: float = 1.0,
    filter_graph: str | None = None,
) -> Path:
    """Encode one small synthetic compositing asset."""
    path.parent.mkdir(parents=True, exist_ok=True)
    args = [
        ffmpeg,
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:size=160x120:rate=30:duration={duration:g}",
    ]
    if filter_graph is not None:
        args.extend(["-vf", filter_graph])
    args.extend(["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)])
    subprocess.run(args, check=True, capture_output=True)
    return path


def _motion_asset(ffmpeg: str, path: Path, *, duration: float = 2.0) -> Path:
    """Encode one time-varying test pattern for seam continuity checks."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=160x120:rate=30:duration={duration:g}",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def _alpha_asset(ffmpeg: str, path: Path) -> Path:
    """Encode one qtrle MOV whose black background carries real alpha."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black@0.0:size=160x120:rate=30:duration=1,format=rgba",
            "-vf",
            "drawbox=x=40:y=30:w=80:h=60:color=red@1.0:t=fill:replace=1,format=argb",
            "-c:v",
            "qtrle",
            "-pix_fmt",
            "argb",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def _packed_alpha_asset(ffmpeg: str, path: Path) -> Path:
    """Encode one ayuv rawvideo AVI with transparent, black and red regions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black@0.0:size=160x120:rate=30:duration=1,format=rgba",
            "-vf",
            "drawbox=x=20:y=20:w=60:h=40:color=black@1.0:t=fill:replace=1,"
            "drawbox=x=80:y=80:w=40:h=30:color=red@1.0:t=fill:replace=1,"
            "format=ayuv",
            "-c:v",
            "rawvideo",
            "-pix_fmt",
            "ayuv",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def _assets(tmp_path: Path, ffmpeg: str) -> Path:
    """Create an asset root with one overlay and one background."""
    root = tmp_path / "assets"
    _asset(
        ffmpeg,
        root / "overlays" / "one.mp4",
        color="black",
        duration=4.0,
        filter_graph="drawbox=x=40:y=30:w=80:h=60:color=red:t=fill",
    )
    _asset(ffmpeg, root / "backgrounds" / "bg_video.mp4", color="blue", duration=4.0)
    return root


def _size_source(ffmpeg: str, path: Path, width: int, height: int) -> Path:
    """Encode one second-long source with audio at an exact frame size."""
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size={width}x{height}:rate=30:duration=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=1",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def _use_assets(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    """Point the engine at one temporary asset root."""
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(root))


def _region_rgb(
    path: Path,
    ffmpeg: str,
    x: int,
    y: int,
    width: int,
    height: int,
) -> tuple[float, float, float]:
    """Return the mean RGB of one fixed region over every decoded frame."""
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
    info = probe_media(path)
    frame_bytes = info.width * info.height * 3
    if not completed.stdout or len(completed.stdout) % frame_bytes != 0:
        raise AssertionError("unexpected raw video size")
    if x + width > info.width or y + height > info.height:
        raise AssertionError("sample region is outside the frame")
    frames = np.frombuffer(completed.stdout, dtype=np.uint8).reshape(
        -1,
        info.height,
        info.width,
        3,
    )
    means = frames[:, y : y + height, x : x + width].mean(axis=(0, 1, 2))
    return float(means[0]), float(means[1]), float(means[2])


def _assert_green(rgb: tuple[float, float, float]) -> None:
    """Assert a decoded region kept the uniformly green main frame."""
    red, green, blue = rgb
    assert green > 100, rgb
    assert green > 1.5 * red and green > 1.5 * blue, rgb


def _assert_red(rgb: tuple[float, float, float]) -> None:
    """Assert a decoded region shows the opaque red figure."""
    red, green, blue = rgb
    assert red > 100, rgb
    assert red > 1.5 * green and red > 1.5 * blue, rgb


def _assert_black(rgb: tuple[float, float, float]) -> None:
    """Assert a decoded region kept the opaque black rectangle."""
    assert max(rgb) < 60, rgb


def _first_frame(path: Path, ffmpeg: str) -> np.ndarray:
    """Decode the first RGB frame of one file."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        check=True,
        capture_output=True,
    )
    info = probe_media(path)
    frame_bytes = info.width * info.height * 3
    if not completed.stdout or len(completed.stdout) != frame_bytes:
        raise AssertionError("unexpected raw frame size")
    return np.frombuffer(completed.stdout, dtype=np.uint8).reshape(info.height, info.width, 3)


def _region_sharpness(
    frame: np.ndarray,
    *,
    x: int,
    y: int,
    width: int,
    height: int,
) -> float:
    """Return mean neighbour delta inside one region; blur lowers it."""
    region = frame[y : y + height, x : x + width].astype(np.int16)
    horizontal = np.abs(np.diff(region, axis=1)).mean()
    vertical = np.abs(np.diff(region, axis=0)).mean()
    return float(horizontal + vertical)


def _consecutive_frame_deltas(path: Path, ffmpeg: str) -> list[float]:
    """Return the mean absolute RGB delta between every pair of frames."""
    info = probe_media(path)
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
    frame_bytes = info.width * info.height * 3
    if not completed.stdout or len(completed.stdout) % frame_bytes != 0:
        raise AssertionError("unexpected raw video size")
    frames = np.frombuffer(completed.stdout, dtype=np.uint8).reshape(
        -1,
        info.height,
        info.width,
        3,
    )
    deltas = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=(1, 2, 3))
    return [float(value) for value in deltas]


def _overlay_params(**updates: Any) -> dict[str, Any]:
    """Return deterministic active overlay parameters."""
    params: dict[str, Any] = {
        "overlay_dir": "overlays",
        "overlay_probability_min": 1.0,
        "overlay_probability_max": 1.0,
        "overlay_blend_mode_enabled": False,
        "overlay_position": "full",
        "overlay_speed_min": 1.0,
        "overlay_speed_max": 1.0,
        "overlay_reverse_enabled": False,
        "overlay_opacity_min": 0.5,
        "overlay_opacity_max": 0.5,
    }
    params.update(updates)
    return params


def _overlay_opaque_params(**updates: Any) -> dict[str, Any]:
    """Return a full-frame overlay without draws that hide its color behavior."""
    params = _overlay_params(
        overlay_opacity_min=1.0,
        overlay_opacity_max=1.0,
        overlay_scale_min=1.0,
        overlay_scale_max=1.0,
        overlay_rotation_pool=[0],
        overlay_hue_shift_enabled=False,
        overlay_flip_horizontal_probability_min=0.0,
        overlay_flip_horizontal_probability_max=0.0,
        overlay_flip_vertical_probability_min=0.0,
        overlay_flip_vertical_probability_max=0.0,
    )
    params.update(updates)
    return params


def _ghost_params(mode: str, **updates: Any) -> dict[str, Any]:
    """Return deterministic active ghost parameters."""
    params: dict[str, Any] = {
        "ghost_composite_mode": mode,
        "ghost_composite_skip_min": 0.0,
        "ghost_composite_skip_max": 0.0,
        "ghost_composite_opacity_min": 0.9,
        "ghost_composite_opacity_max": 0.9,
    }
    params.update(updates)
    return params


def _pip_params(**updates: Any) -> dict[str, Any]:
    """Return deterministic active pip parameters."""
    params: dict[str, Any] = {
        "pip_dir": "backgrounds",
        "pip_skip_min": 0.0,
        "pip_skip_max": 0.0,
        "pip_composite_mode": "pip",
        "pip_composite_position": "center",
        "pip_scale_min": 0.5,
        "pip_scale_max": 0.5,
    }
    params.update(updates)
    return params


def _self_blur_params(**updates: Any) -> dict[str, Any]:
    """Return one active SELF-BLUR configuration that needs no assets."""
    params: dict[str, Any] = {
        "pip_composite_mode": "self_blur",
        "pip_skip_min": 1.0,
        "pip_skip_max": 1.0,
        "pip_scale_min": 0.2,
        "pip_scale_max": 0.2,
        "pip_require_asset": True,
    }
    params.update(updates)
    return params


def test_overlay_renders_an_external_asset(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """An external overlay is applied, measured and manifested."""
    _use_assets(monkeypatch, _assets(tmp_path, ffmpeg_path))
    active = register_effect(monkeypatch, "overlay", _overlay_params())
    neutral = register_effect(
        monkeypatch,
        "overlay",
        _overlay_params(overlay_probability_min=0.0, overlay_probability_max=0.0),
        profile_id="test/overlay-neutral",
    )
    output = tmp_path / "overlay.mp4"
    neutral_output = tmp_path / "overlay-neutral.mp4"
    result = tmp_path / "overlay.json"

    assert render(synthetic_source, output, result, active) == 0
    assert render(synthetic_source, neutral_output, tmp_path / "neutral.json", neutral) == 0
    payload = read_result(result)

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    entry = payload["effects"][0]
    assert entry["applied"] is True and entry["reason"] is None
    assert entry["params"]["asset_id"] == "overlays/one.mp4"
    assert len(entry["params"]["asset_sha256"]) == 64
    assert_measurable_change(synthetic_source, output, neutral_output, _MEASURABLE, ffmpeg_path)


def test_overlay_black_key_reveals_the_main_frame(
    green_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """The near-black background is keyed out while the red figure remains."""
    root = tmp_path / "assets"
    _asset(
        ffmpeg_path,
        root / "overlays" / "keyed.mp4",
        color="black",
        duration=4.0,
        filter_graph="drawbox=x=40:y=30:w=80:h=60:color=red:t=fill",
    )
    _use_assets(monkeypatch, root)
    profile = register_effect(monkeypatch, "overlay", _overlay_opaque_params())
    output = tmp_path / "keyed.mp4"
    result = tmp_path / "keyed.json"

    assert render(green_source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, green_source, output, ffmpeg_path)
    assert payload["effects"][0]["params"]["keyed"] is True
    _assert_green(_region_rgb(output, ffmpeg_path, 10, 10, 20, 20))
    _assert_red(_region_rgb(output, ffmpeg_path, 150, 110, 20, 20))


def test_overlay_keeps_a_real_alpha_asset_transparent(
    green_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """An alpha overlay is never keyed: the main frame shows through."""
    root = tmp_path / "assets"
    _alpha_asset(ffmpeg_path, root / "overlays" / "alpha.mov")
    _use_assets(monkeypatch, root)
    profile = register_effect(monkeypatch, "overlay", _overlay_opaque_params())
    output = tmp_path / "alpha.mp4"
    result = tmp_path / "alpha.json"

    assert render(green_source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, green_source, output, ffmpeg_path)
    assert payload["effects"][0]["params"]["keyed"] is False
    assert payload["effects"][0]["params"]["asset"]["pix_fmt"] == "argb"
    _assert_green(_region_rgb(output, ffmpeg_path, 10, 10, 20, 20))
    _assert_red(_region_rgb(output, ffmpeg_path, 150, 110, 20, 20))


def test_overlay_keeps_a_packed_alpha_asset_unkeyed(
    green_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A packed ayuv alpha plane keeps the black key off the picture."""
    root = tmp_path / "assets"
    _packed_alpha_asset(ffmpeg_path, root / "overlays" / "packed.avi")
    _use_assets(monkeypatch, root)
    profile = register_effect(monkeypatch, "overlay", _overlay_opaque_params())
    output = tmp_path / "packed-alpha.mp4"
    result = tmp_path / "packed-alpha.json"

    assert render(green_source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, green_source, output, ffmpeg_path)
    assert payload["effects"][0]["params"]["keyed"] is False
    assert payload["effects"][0]["params"]["asset"]["pix_fmt"] == "ayuv"
    assert "chromakey" not in payload["filter_complex"]
    _assert_green(_region_rgb(output, ffmpeg_path, 10, 10, 20, 20))
    _assert_black(_region_rgb(output, ffmpeg_path, 50, 50, 20, 20))
    _assert_red(_region_rgb(output, ffmpeg_path, 170, 170, 20, 20))


def test_plain_and_compositing_stages_share_one_filter_chain(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A plain stage feeds compositing, whose output feeds the trailing stage."""
    _use_assets(monkeypatch, _assets(tmp_path, ffmpeg_path))
    profile = register_chain(
        monkeypatch,
        [
            ("brightness", {"brightness_min": 1.0, "brightness_max": 1.0}),
            ("overlay", _overlay_params()),
            (
                "vignette",
                {"vignette_probability_min": 1.0, "vignette_probability_max": 1.0},
            ),
        ],
    )
    output = tmp_path / "chain.mp4"
    result = tmp_path / "chain.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    graph = payload["filter_complex"]
    assert "[vstage0][ov]overlay=" in graph
    assert "[vstage1]vignette=" in graph
    assert "[vstage2]" not in graph and "[vout2]" not in graph
    assert graph.endswith("[0:a:0]anull[aout]")
    assert [entry["applied"] for entry in payload["effects"]] == [True, True, True]


def test_overlay_ping_pong_reverse_changes_the_picture(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A reversed ping-pong keeps the main timeline and changes every loop."""
    root = tmp_path / "assets"
    _asset(
        ffmpeg_path,
        root / "overlays" / "short.mp4",
        color="black",
        duration=0.5,
        filter_graph="drawbox=x=40:y=30:w=80:h=60:color=green:t=fill",
    )
    _use_assets(monkeypatch, root)
    active = register_effect(
        monkeypatch,
        "overlay",
        _overlay_params(
            overlay_reverse_enabled=True,
            overlay_reverse_probability_min=1.0,
            overlay_reverse_probability_max=1.0,
        ),
    )
    neutral = register_effect(
        monkeypatch,
        "overlay",
        _overlay_params(
            overlay_probability_min=0.0,
            overlay_probability_max=0.0,
        ),
        profile_id="test/overlay-reverse-neutral",
    )
    output = tmp_path / "reverse.mp4"
    neutral_output = tmp_path / "reverse-neutral.mp4"
    result = tmp_path / "reverse.json"

    assert render(synthetic_source, output, result, active) == 0
    assert render(synthetic_source, neutral_output, tmp_path / "reverse-n.json", neutral) == 0
    payload = read_result(result)

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    assert payload["effects"][0]["params"]["loop"] == "ping_pong"
    assert payload["effects"][0]["params"]["reverse"] is True
    assert "reverse" in payload["filter_complex"]
    assert "concat=" in payload["filter_complex"]
    assert_measurable_change(synthetic_source, output, neutral_output, _MEASURABLE, ffmpeg_path)


def test_overlay_asset_choice_replays_with_a_pool(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Two renders with the same seed choose the same hashed pool asset."""
    root = tmp_path / "assets"
    _asset(ffmpeg_path, root / "overlays" / "aaa.mp4", color="red", duration=4.0)
    _asset(ffmpeg_path, root / "overlays" / "bbb.mp4", color="blue", duration=4.0)
    _use_assets(monkeypatch, root)
    profile = register_effect(monkeypatch, "overlay", _overlay_params())
    first_result = tmp_path / "pool-first.json"
    second_result = tmp_path / "pool-second.json"

    assert render(synthetic_source, tmp_path / "pool-first.mp4", first_result, profile) == 0
    assert render(synthetic_source, tmp_path / "pool-second.mp4", second_result, profile) == 0
    first = read_result(first_result)
    second = read_result(second_result)

    assert first["filter_complex"] == second["filter_complex"]
    assert first["effects"] == second["effects"]
    params = first["effects"][0]["params"]
    assert params["asset_id"] in {"overlays/aaa.mp4", "overlays/bbb.mp4"}
    assert params["asset_id"] == second["effects"][0]["params"]["asset_id"]
    assert len(params["asset_sha256"]) == 64
    assert params["asset_sha256"] == second["effects"][0]["params"]["asset_sha256"]


def test_skipped_overlay_matches_a_color_only_render(
    full_range_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A skipped overlay cannot hide a full-range source from the color stage."""
    chained = register_chain(
        monkeypatch,
        [
            (
                "overlay",
                _overlay_params(
                    overlay_probability_min=0.0,
                    overlay_probability_max=0.0,
                ),
            ),
            ("brightness", {"brightness_min": 1.0, "brightness_max": 1.0}),
        ],
    )
    color_only = register_effect(
        monkeypatch,
        "brightness",
        {"brightness_min": 1.0, "brightness_max": 1.0},
        profile_id="test/color-only",
    )
    chained_output = tmp_path / "chained.mp4"
    color_output = tmp_path / "color-only.mp4"
    chained_result = tmp_path / "chained.json"

    assert render(full_range_source, chained_output, chained_result, chained) == 0
    assert render(full_range_source, color_output, tmp_path / "color.json", color_only) == 0
    payload = read_result(chained_result)

    assert_render_contract(payload, full_range_source, chained_output, ffmpeg_path)
    assert "in_range=pc:out_range=tv" in payload["filter_complex"]
    assert pixel_delta(color_output, chained_output, ffmpeg_path) == 0.0


def test_overlay_ping_pong_non_integer_ratio_has_no_seam_jump(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A 3 s main over a 2 s asset loops at the asset length, without a jump."""
    root = tmp_path / "assets"
    _motion_asset(ffmpeg_path, root / "overlays" / "moving.mp4")
    _use_assets(monkeypatch, root)
    profile = register_effect(
        monkeypatch,
        "overlay",
        _overlay_opaque_params(overlay_loop_enabled=True, overlay_ping_pong=True),
    )
    output = tmp_path / "non-integer.mp4"
    result = tmp_path / "non-integer.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)
    graph = payload["filter_complex"]

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    assert payload["effects"][0]["params"]["loop"] == "ping_pong"
    assert payload["effects"][0]["params"]["loop_segments"] == 2
    assert graph.count("trim=duration=2.000000") == 2
    assert "trim=duration=1.500000" not in graph
    deltas = _consecutive_frame_deltas(output, ffmpeg_path)
    typical = float(np.median(deltas))
    assert max(deltas) < 4 * typical + 2, (typical, max(deltas))


def test_overlay_ping_pong_keeps_the_main_duration(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A short overlay loops with a bounded ping-pong concat."""
    root = tmp_path / "assets"
    _asset(
        ffmpeg_path,
        root / "overlays" / "short.mp4",
        color="black",
        duration=0.5,
        filter_graph="drawbox=x=40:y=30:w=80:h=60:color=green:t=fill",
    )
    _use_assets(monkeypatch, root)
    profile = register_effect(monkeypatch, "overlay", _overlay_params())
    output = tmp_path / "loop.mp4"
    result = tmp_path / "loop.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    assert payload["effects"][0]["params"]["loop"] == "ping_pong"
    assert "concat=" in payload["filter_complex"]


@pytest.mark.parametrize("mode", ["blurred_clone", "shifted_clone", "solid_color"])
def test_ghost_modes_render_measurable_changes(
    mode: str,
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Every ghost mode composes the frame and preserves the contract."""
    active = register_effect(monkeypatch, "ghost_composite", _ghost_params(mode))
    neutral = register_effect(
        monkeypatch,
        "ghost_composite",
        _ghost_params(mode, ghost_composite_skip_min=1.0, ghost_composite_skip_max=1.0),
        profile_id=f"test/ghost-{mode}-neutral",
    )
    output = tmp_path / f"{mode}.mp4"
    neutral_output = tmp_path / f"{mode}-neutral.mp4"
    result = tmp_path / f"{mode}.json"

    assert render(synthetic_source, output, result, active) == 0
    assert render(synthetic_source, neutral_output, tmp_path / f"{mode}-n.json", neutral) == 0
    payload = read_result(result)

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    entry = payload["effects"][0]
    assert entry["applied"] is True
    assert entry["params"]["mode"] == mode
    assert payload["filter_complex"].count("[vout]") == 1
    assert_measurable_change(synthetic_source, output, neutral_output, _MEASURABLE, ffmpeg_path)


def test_ghost_unknown_mode_fails_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unknown mode is a permanent recipe error at registration time."""
    with pytest.raises(EngineError) as excinfo:
        register_effect(
            monkeypatch,
            "ghost_composite",
            {"ghost_composite_mode": "magic"},
        )

    assert excinfo.value.code == "invalid_job"


def test_pip_prefers_the_canonical_background(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """``bg_video.mp4`` wins over an alphabetically earlier pool file."""
    root = tmp_path / "assets"
    _asset(ffmpeg_path, root / "backgrounds" / "bg_video.mp4", color="blue")
    _asset(ffmpeg_path, root / "backgrounds" / "bg_000.mp4", color="red")
    _use_assets(monkeypatch, root)
    active = register_effect(monkeypatch, "pip_composite", _pip_params())
    neutral = register_effect(
        monkeypatch,
        "pip_composite",
        _pip_params(pip_skip_min=1.0, pip_skip_max=1.0),
        profile_id="test/pip-neutral",
    )
    output = tmp_path / "pip.mp4"
    neutral_output = tmp_path / "pip-neutral.mp4"
    result = tmp_path / "pip.json"

    assert render(synthetic_source, output, result, active) == 0
    assert render(synthetic_source, neutral_output, tmp_path / "pip-n.json", neutral) == 0
    payload = read_result(result)

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    entry = payload["effects"][0]
    assert entry["applied"] is True
    assert entry["params"]["asset_id"] == "backgrounds/bg_video.mp4"
    assert_measurable_change(synthetic_source, output, neutral_output, _MEASURABLE, ffmpeg_path)


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_pip_split_screen_orientations(
    orientation: str,
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Both split-screen orientations keep the main geometry and audio."""
    _use_assets(monkeypatch, _assets(tmp_path, ffmpeg_path))
    profile = register_effect(
        monkeypatch,
        "pip_composite",
        _pip_params(
            pip_composite_mode="split_screen",
            pip_composite_split_orientation=orientation,
        ),
        profile_id=f"test/pip-split-{orientation}",
    )
    output = tmp_path / f"split-{orientation}.mp4"
    result = tmp_path / f"split-{orientation}.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    stack = "hstack" if orientation == "horizontal" else "vstack"
    assert stack in payload["filter_complex"]
    assert payload["effects"][0]["params"]["orientation"] == orientation


@pytest.mark.parametrize(
    ("width", "height", "orientation"),
    [
        (322, 240, "horizontal"),
        (320, 242, "vertical"),
        (4, 4, "horizontal"),
        (4, 4, "vertical"),
    ],
)
def test_pip_split_screen_handles_exact_even_halves(
    width: int,
    height: int,
    orientation: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """An even frame with odd halves renders at its exact geometry."""
    source = _size_source(
        ffmpeg_path,
        tmp_path / f"source-{width}x{height}.mp4",
        width,
        height,
    )
    _use_assets(monkeypatch, _assets(tmp_path, ffmpeg_path))
    profile = register_effect(
        monkeypatch,
        "pip_composite",
        _pip_params(
            pip_composite_mode="split_screen",
            pip_composite_split_orientation=orientation,
        ),
        profile_id=f"test/pip-split-{width}x{height}-{orientation}",
    )
    output = tmp_path / f"split-{width}x{height}-{orientation}.mp4"
    result = tmp_path / f"split-{width}x{height}-{orientation}.json"

    assert render(source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(
        payload,
        source,
        output,
        ffmpeg_path,
        expected_size=(width, height),
    )
    assert payload["effects"][0]["params"]["mode"] == "split_screen"
    assert payload["effects"][0]["params"]["orientation"] == orientation


def test_pip_self_blur_renders_a_blurred_same_clip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """SELF-BLUR keeps 9:16, audio and the size gate without any asset."""
    monkeypatch.delenv(ASSET_ROOTS_ENV, raising=False)
    source = _size_source(ffmpeg_path, tmp_path / "source-1080x1920.mp4", 1080, 1920)
    profile = register_effect(
        monkeypatch,
        "pip_composite",
        _self_blur_params(),
        profile_id="test/pip-self-blur",
    )
    output = tmp_path / "self-blur.mp4"
    result = tmp_path / "self-blur.json"
    commands: list[list[str]] = []
    original = ffmpeg_cmd.run_ffmpeg

    def recording(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        commands.append(list(args))
        return original(args, **kwargs)

    monkeypatch.setattr(ffmpeg_cmd, "run_ffmpeg", recording)

    assert render(source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, source, output, ffmpeg_path)
    graph = payload["filter_complex"]
    assert "split=2[bgsrc][fgsrc]" in graph
    assert "force_original_aspect_ratio=increase" in graph
    assert "crop=1080:1920" in graph
    assert "gblur=sigma=" in graph
    assert "scale=918:1632" in graph
    assert "overlay=(main_w-overlay_w)/2:(main_h-overlay_h)/2" in graph
    assert "[1:v]" not in graph
    entry = payload["effects"][0]
    assert entry["applied"] is True
    assert entry["params"]["mode"] == "self_blur"
    assert 1.10 <= entry["params"]["zoom"] <= 1.30
    assert 30.0 <= entry["params"]["blur_sigma"] <= 50.0
    assert entry["params"]["scale"] == 0.85
    assert entry["params"]["geometry"] == [1080, 1920]
    assert not {"asset", "asset_id", "asset_sha256", "position", "orientation"} & set(
        entry["params"]
    )

    source_size = source.stat().st_size
    actual_size = output.stat().st_size
    size_check = next(check for check in payload["qc"]["checks"] if check["name"] == "output_size")
    assert size_check["status"] == "pass"
    assert size_check["metrics"]["actual_size_bytes"] == actual_size
    assert size_check["metrics"]["source_size_bytes"] == source_size
    assert size_check["metrics"]["limit_bytes"] == min(50_000_000, 2 * source_size)
    assert actual_size < 2 * source_size
    assert actual_size < 50_000_000

    main_args = commands[-1]
    assert "-maxrate" in main_args and "-bufsize" in main_args
    assert main_args[main_args.index("-threads") + 1] == "1"

    source_frame = _first_frame(source, ffmpeg_path)
    output_frame = _first_frame(output, ffmpeg_path)
    border_delta = float(
        np.abs(output_frame[:80, :].astype(np.int16) - source_frame[:80, :].astype(np.int16)).mean()
    )
    assert border_delta > 5.0
    foreground = _region_sharpness(output_frame, x=300, y=600, width=480, height=720)
    background = _region_sharpness(output_frame, x=2, y=600, width=76, height=720)
    assert foreground > 2.0 * background


def test_pip_self_blur_oversize_output_is_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A cap below the real SELF-BLUR output fails the QC size gate."""
    monkeypatch.delenv(ASSET_ROOTS_ENV, raising=False)
    source = _size_source(ffmpeg_path, tmp_path / "source-oversize.mp4", 1080, 1920)
    profile = register_effect(
        monkeypatch,
        "pip_composite",
        _self_blur_params(),
        profile_id="test/pip-self-blur-oversize",
    )
    output = tmp_path / "oversize.mp4"
    result = tmp_path / "oversize.json"

    code = cli_main(
        [
            "render",
            "--input",
            str(source),
            "--output",
            str(output),
            "--profile",
            profile.id,
            "--copy-index",
            "0",
            "--attempt",
            "1",
            "--max-output-bytes",
            "1000",
            "--result",
            str(result),
        ]
    )
    payload = read_result(result)

    assert code == 1
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "output_too_large"
    assert payload["error"]["step"] == "qc"
    assert payload["qc"]["passed"] is False
    assert not output.exists()


def test_missing_assets_are_explicit_skips(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Missing pools and required-asset policies are both visible."""
    root = tmp_path / "assets"
    (root / "overlays").mkdir(parents=True)
    _use_assets(monkeypatch, root)
    profile = register_effect(monkeypatch, "overlay", _overlay_params())
    output = tmp_path / "missing.mp4"
    result = tmp_path / "missing.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(payload, synthetic_source, output, ffmpeg_path)
    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "asset_missing"

    required = register_effect(
        monkeypatch,
        "overlay",
        _overlay_params(overlay_require_asset=True),
        profile_id="test/overlay-required",
    )
    failed = tmp_path / "required.json"
    assert render(synthetic_source, tmp_path / "required.mp4", failed, required) == 1
    assert read_result(failed)["error"]["code"] == "asset_required"


def test_compositing_normalizes_an_odd_source(
    odd_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Compositing effects may crop an odd source to the even contract."""
    profile = register_effect(monkeypatch, "ghost_composite", _ghost_params("solid_color"))
    output = tmp_path / "odd.mp4"
    result = tmp_path / "odd.json"

    assert render(odd_source, output, result, profile) == 0
    payload = read_result(result)

    assert_render_contract(
        payload,
        odd_source,
        output,
        ffmpeg_path,
        expected_size=(320, 240),
    )


def test_replay_is_deterministic(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same seed and profile replay the same graph and manifest."""
    _use_assets(monkeypatch, tmp_path / "assets")
    profile = register_effect(monkeypatch, "ghost_composite", _ghost_params("blurred_clone"))
    first_result = tmp_path / "first.json"
    second_result = tmp_path / "second.json"

    assert render(synthetic_source, tmp_path / "first.mp4", first_result, profile) == 0
    assert render(synthetic_source, tmp_path / "second.mp4", second_result, profile) == 0
    first = read_result(first_result)
    second = read_result(second_result)

    assert first["filter_complex"] == second["filter_complex"]
    assert first["effects"] == second["effects"]


def _overlay_manifest(
    roots: Path,
    assets: list[tuple[str, str]],
    *,
    sha_override: str | None = None,
) -> Path:
    """Write a manifest for already generated overlay assets."""
    entries = [
        {
            "id": overlay_id,
            "path": relative,
            "sha256": sha_override or hashlib.sha256((roots / relative).read_bytes()).hexdigest(),
        }
        for overlay_id, relative in assets
    ]
    manifest = roots.parent / "overlay-manifest.json"
    manifest.write_text(
        json.dumps({"schema_version": 1, "overlays": entries}),
        encoding="utf-8",
    )
    return manifest


def test_overlay_manifest_render_records_choice_and_replays(
    green_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A manifest overlay keys black, records its digest and repeats identically."""
    root = tmp_path / "assets"
    for name, color in (("a", "red"), ("b", "blue")):
        _asset(
            ffmpeg_path,
            root / "overlays" / f"{name}.mp4",
            color="black",
            duration=4.0,
            filter_graph=f"drawbox=x=40:y=30:w=80:h=60:color={color}:t=fill",
        )
    _use_assets(monkeypatch, root)
    manifest = _overlay_manifest(
        root,
        [("zeta", "overlays/b.mp4"), ("alpha", "overlays/a.mp4")],
    )
    profile = register_effect(monkeypatch, "overlay", _overlay_opaque_params())
    first_result = tmp_path / "first.json"
    second_result = tmp_path / "second.json"
    first_output = tmp_path / "first.mp4"
    second_output = tmp_path / "second.mp4"

    assert (
        render(
            green_source,
            first_output,
            first_result,
            profile,
            seed=4242,
            overlay_manifest=manifest,
        )
        == 0
    )
    assert (
        render(
            green_source,
            second_output,
            second_result,
            profile,
            seed=4242,
            overlay_manifest=manifest,
        )
        == 0
    )
    first = read_result(first_result)
    second = read_result(second_result)
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()

    assert_render_contract(first, green_source, first_output, ffmpeg_path)
    overlay = first["overlay"]
    assert overlay["manifest_sha256"] == digest
    assert overlay["decision"] == "apply"
    assert overlay["asset_id"] in {"alpha", "zeta"}
    assert overlay["asset_sha256"] in {
        hashlib.sha256((root / "overlays" / "a.mp4").read_bytes()).hexdigest(),
        hashlib.sha256((root / "overlays" / "b.mp4").read_bytes()).hexdigest(),
    }
    params = overlay["params"]
    assert isinstance(params["roll"], (int, float))
    assert isinstance(params["probability"], (int, float))
    assert params["roll"] == first["effects"][0]["params"]["roll"]
    assert params["probability"] == first["effects"][0]["params"]["probability"]
    assert params["decision"] == "apply"
    assert first["effects"][0]["params"]["decision"] == "apply"
    assert first["effects"][0]["params"]["keyed"] is True
    assert "--overlay-manifest" in first["repeat_command"]
    assert str(manifest) in first["repeat_command"]
    checks = {check["name"] for check in first["qc"]["checks"]}
    assert {"black_frames", "crop", "freeze", "uniform_frames"} <= checks
    assert first["overlay"] == second["overlay"]
    assert first["effects"] == second["effects"]
    assert first["filter_complex"] == second["filter_complex"]
    _assert_green(_region_rgb(first_output, ffmpeg_path, 10, 10, 20, 20))
    _assert_red(_region_rgb(first_output, ffmpeg_path, 150, 110, 20, 20))


def test_overlay_manifest_without_overlay_effect_fails_before_render(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A manifest for a profile without overlay is a validation failure."""
    root = tmp_path / "assets"
    _asset(ffmpeg_path, root / "overlays" / "a.mp4", color="black")
    _use_assets(monkeypatch, root)
    manifest = _overlay_manifest(root, [("alpha", "overlays/a.mp4")])
    profile = register_effect(
        monkeypatch,
        "brightness",
        {"brightness_min": 1.0, "brightness_max": 1.0},
    )
    output = tmp_path / "no-overlay.mp4"
    result = tmp_path / "no-overlay.json"

    assert (
        render(
            synthetic_source,
            output,
            result,
            profile,
            overlay_manifest=manifest,
        )
        == 1
    )
    payload = read_result(result)
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "invalid_job"
    assert payload["error"]["step"] == "validate"
    assert not output.exists()


def test_overlay_manifest_sha_mismatch_publishes_nothing(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A changed asset is rejected before rendering and publishes no output."""
    root = tmp_path / "assets"
    _asset(ffmpeg_path, root / "overlays" / "a.mp4", color="black")
    _use_assets(monkeypatch, root)
    manifest = _overlay_manifest(
        root,
        [("alpha", "overlays/a.mp4")],
        sha_override="0" * 64,
    )
    profile = register_effect(monkeypatch, "overlay", _overlay_opaque_params())
    output = tmp_path / "bad-sha.mp4"
    result = tmp_path / "bad-sha.json"

    assert (
        render(
            synthetic_source,
            output,
            result,
            profile,
            overlay_manifest=manifest,
        )
        == 1
    )
    payload = read_result(result)
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "asset_invalid"
    assert not output.exists()


def test_overlay_manifest_incomplete_publishes_nothing(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A manifest entry without sha256 is rejected before rendering."""
    root = tmp_path / "assets"
    _asset(ffmpeg_path, root / "overlays" / "a.mp4", color="black")
    _use_assets(monkeypatch, root)
    manifest = tmp_path / "incomplete.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "overlays": [{"id": "alpha", "path": "overlays/a.mp4"}],
            }
        ),
        encoding="utf-8",
    )
    profile = register_effect(monkeypatch, "overlay", _overlay_opaque_params())
    output = tmp_path / "incomplete.mp4"
    result = tmp_path / "incomplete-result.json"

    assert (
        render(
            synthetic_source,
            output,
            result,
            profile,
            overlay_manifest=manifest,
        )
        == 1
    )
    payload = read_result(result)
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "asset_invalid"
    assert not output.exists()
