"""Unit tests for the compositing effect wave: overlay, ghost and pip."""

from __future__ import annotations

import random
import re
from pathlib import Path
from typing import Any, get_args

import pytest
from pydantic import ValidationError

from video_uniq_engine.effects import compose_filter
from video_uniq_engine.effects.config import (
    ASSET_ROOTS_ENV,
    AssetChoice,
    AssetRecord,
    choose_asset,
)
from video_uniq_engine.effects.ghost_composite import plan_ghost_composite
from video_uniq_engine.effects.overlay import plan_overlay
from video_uniq_engine.effects.params import SEED_OFFSETS
from video_uniq_engine.effects.pip_composite import plan_pip_composite
from video_uniq_engine.effects.plan import EffectContext
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.seed import derive_seed
from video_uniq_engine.schemas.effect.compositing_params import (
    GhostCompositeParams,
    OverlayParams,
    PipCompositeParams,
    PipMode,
)
from video_uniq_engine.schemas.effect.models import AssetInput, EffectPlan
from video_uniq_engine.schemas.media.models import MediaInfo
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import AppliedEffect


def _media(
    *,
    width: int = 320,
    height: int = 240,
    duration: float = 2.0,
    fps: float = 30.0,
    pix_fmt: str | None = "yuv420p",
    color_range: str | None = "tv",
    colorspace: str | None = "bt709",
) -> MediaInfo:
    """Build one probed-media record without touching FFmpeg."""
    return MediaInfo(
        path=Path("source.mp4"),
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        nominal_fps=fps,
        video_duration=duration,
        audio_duration=duration,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        pix_fmt=pix_fmt,
        color_range=color_range,
        colorspace=colorspace,
    )


def _context(
    *,
    duration: float = 2.0,
    seed: int = 7,
    width: int = 320,
    height: int = 240,
    pix_fmt: str | None = "yuv420p",
    color_range: str | None = "tv",
    colorspace: str | None = "bt709",
):
    """Build one planning context."""
    return EffectContext(
        source=_media(
            width=width,
            height=height,
            duration=duration,
            pix_fmt=pix_fmt,
            color_range=color_range,
            colorspace=colorspace,
        ),
        input_duration=duration,
        seed=seed,
        strip_fps=True,
        has_audio=True,
    )


def _record(name: str, *, duration: float = 1.0, pix_fmt: str = "yuv420p") -> AssetRecord:
    """Build one fake probed asset."""
    return AssetRecord(
        path=Path(f"/assets/{name}"),
        asset_id=name,
        sha256="a" * 64,
        info=_media(width=160, height=120, duration=duration, pix_fmt=pix_fmt),
    )


def _fake_choice(monkeypatch: pytest.MonkeyPatch, module: str, record: AssetRecord | None):
    """Replace one module's asset choice with a fixed outcome."""
    monkeypatch.setattr(
        f"video_uniq_engine.effects.{module}.choose_asset",
        lambda *args, **kwargs: AssetChoice(record, None if record else "asset_missing"),
    )


def _fake_background(monkeypatch: pytest.MonkeyPatch, record: AssetRecord | None):
    """Replace the pip background choice with a fixed outcome."""
    monkeypatch.setattr(
        "video_uniq_engine.effects.pip_composite.background_choice",
        lambda *args, **kwargs: AssetChoice(record, None if record else "asset_missing"),
    )


def test_compositing_seed_offsets() -> None:
    """The three effects own the donor seed namespaces."""
    assert SEED_OFFSETS["overlay"] == 500
    assert SEED_OFFSETS["ghost_composite"] == 1100
    assert SEED_OFFSETS["pip_composite"] == 1200


def test_overlay_full_plan_is_multi_input(monkeypatch: pytest.MonkeyPatch) -> None:
    """A full overlay covers the frame, keys black and returns ``[vout2]``."""
    record = _record("overlays/one.mp4")
    _fake_choice(monkeypatch, "overlay", record)
    params = OverlayParams(
        overlay_probability_min=1.0,
        overlay_probability_max=1.0,
        overlay_scale_min=0.8,
        overlay_scale_max=0.8,
        overlay_speed_min=1.0,
        overlay_speed_max=1.0,
        overlay_blend_mode_enabled=False,
        overlay_position="full",
    )

    plan = plan_overlay(_context(seed=11), params)

    assert plan.filter_complex is not None
    graph = plan.filter_complex
    assert graph.startswith("[1:v]")
    assert "chromakey=color=0x000000:similarity=0.050000" in graph
    assert "format=yuva420p" in graph
    assert "colorchannelmixer=aa=" in graph
    assert "scale=320:240" in graph
    assert graph.endswith("[vout2]")
    assert plan.extra_inputs[0].path == record.path
    assert plan.extra_inputs[0].input_index == 1
    assert plan.extra_inputs[0].loop == "none"
    entry = plan.applied_effects[0]
    assert entry.applied is True and entry.reason is None
    assert entry.params["asset_sha256"] == "a" * 64
    assert entry.params["asset_id"] == "overlays/one.mp4"


def test_overlay_loops_a_short_asset_with_ping_pong(monkeypatch: pytest.MonkeyPatch) -> None:
    """A short asset is repeated with a bounded forward/reverse concat."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/short.mp4", duration=1.0))
    params = OverlayParams(
        overlay_probability_min=1.0,
        overlay_probability_max=1.0,
        overlay_speed_min=1.0,
        overlay_speed_max=1.0,
        overlay_reverse_enabled=False,
        overlay_loop_enabled=True,
        overlay_ping_pong=True,
        overlay_blend_mode_enabled=False,
    )

    plan = plan_overlay(_context(duration=2.0), params)

    assert plan.filter_complex is not None
    assert "split=2[cyc0][cyc1]" in plan.filter_complex
    assert "concat=n=2:v=1:a=0" in plan.filter_complex
    assert plan.applied_effects[0].params["loop"] == "ping_pong"


def test_overlay_rejects_an_unbounded_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """A loop above the safe repeat limit fails before FFmpeg runs."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/tiny.mp4", duration=0.0001))
    params = OverlayParams(
        overlay_probability_min=1.0,
        overlay_probability_max=1.0,
        overlay_speed_min=1.0,
        overlay_speed_max=1.0,
        overlay_loop_enabled=True,
        overlay_ping_pong=False,
        overlay_reverse_enabled=False,
        overlay_blend_mode_enabled=False,
    )

    with pytest.raises(EngineError) as excinfo:
        plan_overlay(_context(duration=10.0), params)

    assert excinfo.value.code == "overlay_loop_limit"


def test_overlay_missing_asset_is_an_explicit_skip(monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing pool is reported as a skip instead of a silent passthrough."""
    _fake_choice(monkeypatch, "overlay", None)
    params = OverlayParams(
        overlay_probability_min=1.0,
        overlay_probability_max=1.0,
        overlay_blend_mode_enabled=False,
    )

    plan = plan_overlay(_context(), params)

    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "asset_missing"
    assert plan.extra_inputs == ()
    assert plan.filter_complex is None


def test_overlay_required_asset_fails_preflight(monkeypatch: pytest.MonkeyPatch) -> None:
    """A profile that requires its asset does not silently skip."""
    _fake_choice(monkeypatch, "overlay", None)

    with pytest.raises(EngineError) as excinfo:
        plan_overlay(_context(), OverlayParams(overlay_require_asset=True))

    assert excinfo.value.code == "asset_required"


@pytest.mark.parametrize("directory", ["../escape", "/absolute", "a/../b"])
def test_overlay_rejects_unsafe_directories(directory: str) -> None:
    """Asset directories cannot leave their configured root."""
    with pytest.raises(ValidationError):
        OverlayParams(overlay_dir=directory)


def test_choose_asset_rejects_a_symlink_escape(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A symlink inside the pool cannot point outside the asset root."""
    root = tmp_path / "assets"
    pool = root / "overlays"
    pool.mkdir(parents=True)
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"not media")
    (pool / "evil.mp4").symlink_to(outside)
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(root))

    with pytest.raises(EngineError) as excinfo:
        choose_asset("overlays", rng=random.Random(1))

    assert excinfo.value.code == "asset_invalid"


def test_choose_asset_reports_unavailable_roots(monkeypatch: pytest.MonkeyPatch) -> None:
    """No configured root is an explicit reason, not an exception."""
    monkeypatch.delenv(ASSET_ROOTS_ENV, raising=False)

    choice = choose_asset("overlays", rng=random.Random(1))

    assert choice.asset is None
    assert choice.reason == "asset_root_unavailable"


def test_choose_asset_reports_a_missing_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A root without the named directory produces a plain miss."""
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(tmp_path / "assets"))

    choice = choose_asset("overlays", rng=random.Random(1))

    assert choice.asset is None
    assert choice.reason == "asset_missing"


def test_choose_asset_rejects_a_symlinked_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A directory symlink cannot point outside its root."""
    root = tmp_path / "assets"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "overlays").symlink_to(outside)
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(root))

    with pytest.raises(EngineError) as excinfo:
        choose_asset("overlays", rng=random.Random(1))

    assert excinfo.value.code == "asset_invalid"


def test_choose_asset_reports_a_broken_asset(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A file that cannot be probed becomes an explicit invalid-asset miss."""
    pool = tmp_path / "assets" / "overlays"
    pool.mkdir(parents=True)
    (pool / "broken.mp4").write_bytes(b"not media")
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(tmp_path / "assets"))
    monkeypatch.setattr(
        "video_uniq_engine.effects.config.probe_media",
        lambda path: (_ for _ in ()).throw(EngineError("probe_failed", "broken")),
    )

    choice = choose_asset("overlays", rng=random.Random(1))

    assert choice.asset is None
    assert choice.reason == "asset_invalid"


def test_choose_asset_filters_prefix_and_falls_back_in_name_order(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing preferred name falls back to the first file in name order."""
    pool = tmp_path / "assets" / "backgrounds"
    pool.mkdir(parents=True)
    (pool / "bg_zzz.mp4").write_bytes(b"fake")
    (pool / "note.txt").write_text("ignored", encoding="utf-8")
    (pool / "other.mp4").write_bytes(b"fake")
    (pool / "bg_000.mp4").write_bytes(b"fake")
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(tmp_path / "assets"))
    monkeypatch.setattr(
        "video_uniq_engine.effects.config._load",
        lambda path, asset_id: AssetRecord(
            path=path,
            asset_id=asset_id,
            sha256="c" * 64,
            info=_media(),
        ),
    )

    choice = choose_asset(
        "backgrounds",
        rng=random.Random(1),
        preferred="bg_missing.mp4",
        prefix="bg_",
        randomize=False,
    )

    assert choice.asset is not None
    assert choice.asset.asset_id == "backgrounds/bg_000.mp4"


def test_choose_asset_rejects_unsafe_directories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A direct caller cannot bypass the typed directory validator."""
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(tmp_path))

    with pytest.raises(EngineError) as excinfo:
        choose_asset("../overlays", rng=random.Random(1))

    assert excinfo.value.code == "asset_invalid"


def test_overlay_draws_are_deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same seed replays the same overlay decisions."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/one.mp4"))
    params = OverlayParams(
        overlay_probability_min=1.0,
        overlay_probability_max=1.0,
        overlay_blend_mode_enabled=True,
    )

    first = plan_overlay(_context(seed=99), params)
    second = plan_overlay(_context(seed=99), params)

    assert first.filter_complex == second.filter_complex
    assert first.applied_effects == second.applied_effects


def _overlay_params(**updates: Any) -> OverlayParams:
    """Return deterministic overlay parameters for graph-shape tests."""
    base: dict[str, Any] = {
        "overlay_probability_min": 1.0,
        "overlay_probability_max": 1.0,
        "overlay_scale_min": 1.0,
        "overlay_scale_max": 1.0,
        "overlay_speed_min": 1.0,
        "overlay_speed_max": 1.0,
        "overlay_opacity_min": 0.5,
        "overlay_opacity_max": 0.5,
        "overlay_blend_mode_enabled": False,
        "overlay_hue_shift_enabled": False,
        "overlay_flip_horizontal_probability_min": 0.0,
        "overlay_flip_horizontal_probability_max": 0.0,
        "overlay_flip_vertical_probability_min": 0.0,
        "overlay_flip_vertical_probability_max": 0.0,
        "overlay_reverse_enabled": False,
        "overlay_rotation_pool": (0,),
        "overlay_loop_enabled": False,
    }
    base.update(updates)
    return OverlayParams(**base)


@pytest.mark.parametrize(
    ("position", "size", "coords", "crop"),
    [
        ("full", "320:240", "0:0", None),
        ("center", "224:168", "(main_w-overlay_w)/2:(main_h-overlay_h)/2", None),
        ("top", "320:240", "0:0", "crop=320:120:0:0"),
        ("bottom", "320:240", "0:main_h-overlay_h", "crop=320:120:0:120"),
    ],
)
def test_overlay_positions_shape_the_graph(
    monkeypatch: pytest.MonkeyPatch,
    position: str,
    size: str,
    coords: str,
    crop: str | None,
) -> None:
    """Each position keeps its donor scale and crop window."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/one.mp4"))
    plan = plan_overlay(
        _context(),
        _overlay_params(overlay_position=position),  # type: ignore[arg-type]
    )

    graph = plan.filter_complex or ""
    assert f"scale={size}" in graph
    assert f"overlay={coords}" in graph
    if crop is None:
        assert "crop=" not in graph
    else:
        assert crop in graph


def test_overlay_random_offset_stays_inside_the_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The random position is a bounded fraction of the spare area."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/one.mp4"))

    plan = plan_overlay(_context(), _overlay_params(overlay_position="random_offset"))

    graph = plan.filter_complex or ""
    assert "*(main_w-overlay_w)" in graph
    assert "*(main_h-overlay_h)" in graph


def test_overlay_normalizes_an_odd_frame(monkeypatch: pytest.MonkeyPatch) -> None:
    """An odd source is cropped to even before the overlay merge."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/one.mp4"))

    plan = plan_overlay(_context(width=321, height=240), _overlay_params())

    graph = plan.filter_complex or ""
    assert graph.startswith("[vin]crop=320:240[main];")
    assert plan.geometry is not None
    assert (plan.geometry.width, plan.geometry.height) == (320, 240)


def test_overlay_blend_mode_masks_the_overlay_alpha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A non-normal blend keeps the keyed alpha as its mask."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/one.mp4"))

    plan = plan_overlay(
        _context(),
        _overlay_params(
            overlay_position="top",
            overlay_blend_mode_enabled=True,
            overlay_blend_mode_pool=("multiply",),
        ),
    )

    graph = plan.filter_complex or ""
    assert "blend=all_mode=multiply" in graph
    assert "alphaextract" in graph
    assert "crop=320:120:0:0" in graph
    assert plan.applied_effects[0].params["blend"] == "multiply"


@pytest.mark.parametrize(
    ("angle", "transposes"),
    [(90, 1), (180, 2), (270, 1)],
)
def test_overlay_rotations_use_transpose(
    monkeypatch: pytest.MonkeyPatch,
    angle: int,
    transposes: int,
) -> None:
    """The donor rotation pool maps onto FFmpeg transpose filters."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/one.mp4"))

    plan = plan_overlay(
        _context(),
        _overlay_params(overlay_rotation_pool=(angle,)),  # type: ignore[arg-type]
    )

    graph = plan.filter_complex or ""
    assert graph.count("transpose=") == transposes


def test_overlay_flips_and_alpha_asset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forced flips appear, while an asset alpha plane is never keyed."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/alpha.mov", pix_fmt="yuva420p"))

    plan = plan_overlay(
        _context(),
        _overlay_params(
            overlay_flip_horizontal_probability_min=1.0,
            overlay_flip_horizontal_probability_max=1.0,
            overlay_flip_vertical_probability_min=1.0,
            overlay_flip_vertical_probability_max=1.0,
            overlay_opacity_min=1.0,
            overlay_opacity_max=1.0,
        ),
    )

    graph = plan.filter_complex or ""
    assert "hflip" in graph and "vflip" in graph
    assert "chromakey" not in graph
    assert "colorchannelmixer" not in graph
    assert plan.applied_effects[0].params["keyed"] is False


@pytest.mark.parametrize("pixel_format", ["ayuv", "vuya", "uyva"])
def test_overlay_packed_alpha_assets_are_never_keyed(
    pixel_format: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Packed YUV alpha layouts suppress the black key like planar alpha."""
    _fake_choice(
        monkeypatch,
        "overlay",
        _record("overlays/packed.avi", pix_fmt=pixel_format),
    )
    plan = plan_overlay(_context(), _overlay_params())

    graph = plan.filter_complex or ""
    assert "chromakey" not in graph
    assert plan.applied_effects[0].params["keyed"] is False
    assert plan.applied_effects[0].params["asset"]["pix_fmt"] == pixel_format


def test_overlay_stream_loop_and_disabled_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """A short asset either streams or stays a single trimmed pass."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/short.mp4", duration=0.5))
    stream = plan_overlay(
        _context(duration=2.0),
        _overlay_params(
            overlay_loop_enabled=True,
            overlay_ping_pong=False,
            overlay_reverse_enabled=False,
        ),
    )
    single = plan_overlay(_context(duration=2.0), _overlay_params())

    assert stream.filter_complex is not None
    assert "concat=" not in stream.filter_complex
    assert "trim=duration=2.000000" in stream.filter_complex
    assert stream.extra_inputs[0].loop == "stream"
    assert stream.applied_effects[0].params["loop"] == "stream"
    assert single.filter_complex is not None
    assert "trim=duration=0.500000" in single.filter_complex
    assert single.extra_inputs[0].loop == "none"
    assert single.applied_effects[0].params["loop"] == "none"


def test_overlay_speed_and_reverse_appear_in_the_no_loop_graph(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Speed retimes the asset and reverse buffers only the used tail."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/long.mp4", duration=4.0))
    plan = plan_overlay(
        _context(duration=2.0),
        _overlay_params(
            overlay_speed_min=1.5,
            overlay_speed_max=1.5,
            overlay_reverse_enabled=True,
            overlay_reverse_probability_min=1.0,
            overlay_reverse_probability_max=1.0,
        ),
    )

    graph = plan.filter_complex or ""
    assert "setpts=PTS/1.500000,trim=start=0.666667:duration=2.000000" in graph
    assert "setpts=PTS-STARTPTS,reverse,setpts=PTS-STARTPTS" in graph
    params = plan.applied_effects[0].params
    assert params["speed"] == 1.5
    assert params["reverse"] is True
    assert params["reverse_skipped"] is None
    assert params["loop"] == "none"


def test_overlay_ping_pong_honors_the_reverse_draw(monkeypatch: pytest.MonkeyPatch) -> None:
    """A reversed ping-pong starts with the reversed cycle and alternates."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/short.mp4", duration=0.5))
    plan = plan_overlay(
        _context(duration=2.0),
        _overlay_params(
            overlay_loop_enabled=True,
            overlay_ping_pong=True,
            overlay_reverse_enabled=True,
            overlay_reverse_probability_min=1.0,
            overlay_reverse_probability_max=1.0,
        ),
    )

    graph = plan.filter_complex or ""
    assert "split=4" in graph
    assert "[cyc0]trim=duration=0.500000,setpts=PTS-STARTPTS,reverse" in graph
    assert "[cyc1]trim=duration=0.500000,setpts=PTS-STARTPTS[seg1]" in graph
    assert "concat=n=4:v=1:a=0" in graph
    params = plan.applied_effects[0].params
    assert params["loop"] == "ping_pong"
    assert params["reverse"] is True


def test_overlay_stream_loop_keeps_speed_but_drops_unbounded_reverse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A never-ending stream keeps speed and cannot buffer a finite reverse."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/medium.mp4", duration=0.5))
    plan = plan_overlay(
        _context(duration=5.0),
        _overlay_params(
            overlay_loop_enabled=True,
            overlay_ping_pong=False,
            overlay_speed_min=1.5,
            overlay_speed_max=1.5,
            overlay_reverse_enabled=True,
            overlay_reverse_probability_min=1.0,
            overlay_reverse_probability_max=1.0,
        ),
    )

    graph = plan.filter_complex or ""
    assert "setpts=PTS/1.500000" in graph
    assert ",reverse," not in graph
    assert "trim=duration=5.000000" in graph
    assert plan.extra_inputs[0].loop == "stream"
    params = plan.applied_effects[0].params
    assert params["loop"] == "stream"
    assert params["speed"] == 1.5
    assert params["reverse"] is False


def test_overlay_skips_reverse_for_an_oversized_asset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reverse stays inside the bounded filter buffer on a long asset."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/huge.mp4", duration=100.0))
    plan = plan_overlay(
        _context(duration=200.0),
        _overlay_params(
            overlay_reverse_enabled=True,
            overlay_reverse_probability_min=1.0,
            overlay_reverse_probability_max=1.0,
        ),
    )

    graph = plan.filter_complex or ""
    assert "reverse" not in graph
    params = plan.applied_effects[0].params
    assert params["reverse"] is False
    assert params["reverse_skipped"] == "reverse_memory_budget"


def test_overlay_reverse_buffers_only_the_trimmed_tail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 50 s asset trimmed to 2 s reverses only those 2 s, not the whole file."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/long.mp4", duration=50.0))
    plan = plan_overlay(
        _context(duration=2.0),
        _overlay_params(
            overlay_reverse_enabled=True,
            overlay_reverse_probability_min=1.0,
            overlay_reverse_probability_max=1.0,
        ),
    )

    graph = plan.filter_complex or ""
    assert "trim=start=48.000000:duration=2.000000,setpts=PTS-STARTPTS,reverse" in graph
    params = plan.applied_effects[0].params
    assert params["reverse"] is True
    assert params["reverse_skipped"] is None


def test_overlay_reverse_budget_counts_frames_not_retimed_seconds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Speed 3 does not shrink the 180 s frame buffer below the memory budget."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/huge.mp4", duration=180.0))
    plan = plan_overlay(
        _context(duration=200.0, width=1920, height=1080),
        _overlay_params(
            overlay_speed_min=3.0,
            overlay_speed_max=3.0,
            overlay_reverse_enabled=True,
            overlay_reverse_probability_min=1.0,
            overlay_reverse_probability_max=1.0,
        ),
    )

    graph = plan.filter_complex or ""
    assert "reverse" not in graph
    params = plan.applied_effects[0].params
    assert params["speed"] == 3.0
    assert params["reverse"] is False
    assert params["reverse_skipped"] == "reverse_memory_budget"


def test_overlay_ping_pong_segments_use_the_effective_asset_duration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 2.2 s main over a 2.0 s asset reverses from the asset's end frame."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/two.mp4", duration=2.0))
    plan = plan_overlay(
        _context(duration=2.2),
        _overlay_params(
            overlay_loop_enabled=True,
            overlay_ping_pong=True,
            overlay_reverse_enabled=False,
        ),
    )

    graph = plan.filter_complex or ""
    assert graph.count("trim=duration=2.000000,setpts=PTS-STARTPTS") == 2
    assert "trim=duration=1.100000" not in graph
    assert "trim=duration=2.200000" in graph
    params = plan.applied_effects[0].params
    assert params["loop"] == "ping_pong"
    assert params["loop_segments"] == 2


def test_overlay_skip_canonicalizes_a_full_range_source() -> None:
    """A skipped overlay still honors the canonical color contract."""
    params = OverlayParams(overlay_probability_min=0.0, overlay_probability_max=0.0)

    plan = plan_overlay(
        _context(pix_fmt="yuvj420p", color_range="pc", colorspace="bt709"),
        params,
    )

    assert plan.applied_effects[0].applied is False
    assert plan.filter_complex is not None
    assert "[vin]scale=in_color_matrix=bt709:out_color_matrix=bt709:" in plan.filter_complex
    assert "in_range=pc:out_range=tv" in plan.filter_complex
    assert plan.qc_profile.output_color is not None


def test_overlay_rejects_a_zero_length_asset(monkeypatch: pytest.MonkeyPatch) -> None:
    """An asset with no usable duration cannot be looped meaningfully."""
    _fake_choice(monkeypatch, "overlay", _record("overlays/empty.mp4", duration=0.0))

    with pytest.raises(EngineError) as excinfo:
        plan_overlay(_context(), _overlay_params(overlay_loop_enabled=True))

    assert excinfo.value.code == "asset_invalid"


def test_ghost_modes_build_their_donor_graphs() -> None:
    """Each ghost mode keeps the split/alpha/overlay shape."""
    base = GhostCompositeParams(
        ghost_composite_skip_min=0.0,
        ghost_composite_skip_max=0.0,
        ghost_composite_opacity_min=0.9,
        ghost_composite_opacity_max=0.9,
    )
    blurred = plan_ghost_composite(
        _context(),
        base.model_copy(update={"ghost_composite_mode": "blurred_clone"}),
    )
    shifted = plan_ghost_composite(
        _context(),
        base.model_copy(update={"ghost_composite_mode": "shifted_clone"}),
    )
    solid = plan_ghost_composite(
        _context(),
        base.model_copy(update={"ghost_composite_mode": "solid_color"}),
    )

    assert "gblur=sigma=" in (blurred.filter_complex or "")
    assert "crop=w='max(2,iw/" in (shifted.filter_complex or "")
    assert "scale=320:240" in (shifted.filter_complex or "")
    assert "drawbox=" in (solid.filter_complex or "")
    for plan in (blurred, shifted, solid):
        assert plan.filter_complex is not None
        assert "split=2" in plan.filter_complex
        assert "colorchannelmixer=aa=0.900000" in plan.filter_complex
        assert plan.filter_complex.endswith("[vout2]")
        assert plan.extra_inputs == ()
        assert plan.qc_profile.temporal_mapping == "identity"


def test_ghost_unknown_mode_is_a_validation_error() -> None:
    """An unknown ghost mode cannot reach the planner."""
    with pytest.raises(ValidationError):
        GhostCompositeParams(ghost_composite_mode="magic")  # type: ignore[arg-type]


def test_ghost_skip_is_explicit_and_manifested() -> None:
    """A full skip chance produces an applied=false entry with a reason."""
    params = GhostCompositeParams(
        ghost_composite_mode="solid_color",
        ghost_composite_skip_min=1.0,
        ghost_composite_skip_max=1.0,
    )

    plan = plan_ghost_composite(_context(), params)

    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "probability_skip"
    assert plan.filter_complex is None


def test_ghost_skip_normalizes_an_odd_frame() -> None:
    """A skipped ghost stage still crops an odd frame to the even contract."""
    params = GhostCompositeParams(
        ghost_composite_mode="solid_color",
        ghost_composite_skip_min=1.0,
        ghost_composite_skip_max=1.0,
    )

    plan = plan_ghost_composite(_context(width=321, height=240), params)

    assert plan.filter_complex == "[vin]crop=320:240[vout]"
    assert plan.applied_effects[0].applied is False


def test_pip_inset_is_trimmed_and_looped(monkeypatch: pytest.MonkeyPatch) -> None:
    """A pip background is a stream-looped input trimmed to the main duration."""
    _fake_background(monkeypatch, _record("backgrounds/bg_video.mp4", duration=0.5))
    params = PipCompositeParams(
        pip_skip_min=0.0,
        pip_skip_max=0.0,
        pip_composite_mode="pip",
        pip_composite_position="top_right",
        pip_scale_min=0.5,
        pip_scale_max=0.5,
    )

    plan = plan_pip_composite(_context(duration=2.0), params)

    assert plan.filter_complex is not None
    graph = plan.filter_complex
    assert graph.startswith("[1:v]scale=320:240")
    assert "overlay=160:0:eof_action=pass" in graph
    assert "trim=duration=2.000000" in graph
    assert graph.endswith("[vout2]")
    assert plan.extra_inputs[0].loop == "stream"
    assert plan.extra_inputs[0].trim == 2.0
    assert plan.applied_effects[0].params["asset_id"] == "backgrounds/bg_video.mp4"


@pytest.mark.parametrize(
    ("orientation", "expected"),
    [("horizontal", "hstack=inputs=2"), ("vertical", "vstack=inputs=2")],
)
def test_pip_split_screen_orientation(
    monkeypatch: pytest.MonkeyPatch,
    orientation: str,
    expected: str,
) -> None:
    """Only split_screen consumes the orientation pool."""
    _fake_background(monkeypatch, _record("backgrounds/bg.mp4"))
    params = PipCompositeParams(
        pip_skip_min=0.0,
        pip_skip_max=0.0,
        pip_composite_mode="split_screen",
        pip_composite_split_orientation=orientation,  # type: ignore[arg-type]
    )

    plan = plan_pip_composite(_context(), params)

    assert plan.filter_complex is not None
    assert expected in plan.filter_complex
    assert "trim=duration=2.000000" in plan.filter_complex


@pytest.mark.parametrize(
    ("width", "height", "orientation", "scales"),
    [
        (322, 240, "horizontal", ("scale=160:240", "scale=162:240")),
        (320, 242, "vertical", ("scale=320:120", "scale=320:122")),
    ],
)
def test_pip_split_screen_sizes_both_halves_even(
    monkeypatch: pytest.MonkeyPatch,
    width: int,
    height: int,
    orientation: str,
    scales: tuple[str, str],
) -> None:
    """A non-divisible even frame keeps two even halves and its exact size."""
    _fake_background(monkeypatch, _record("backgrounds/bg.mp4"))
    params = PipCompositeParams(
        pip_skip_min=0.0,
        pip_skip_max=0.0,
        pip_composite_mode="split_screen",
        pip_composite_split_orientation=orientation,  # type: ignore[arg-type]
    )

    plan = plan_pip_composite(_context(width=width, height=height), params)

    graph = plan.filter_complex or ""
    for scale in scales:
        assert scale in graph
    assert plan.applied_effects[0].params["geometry"] == [width, height]


def test_pip_split_screen_scales_back_a_two_pixel_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A two-pixel frame stacks minimum halves and returns to its own size."""
    _fake_background(monkeypatch, _record("backgrounds/bg.mp4"))
    params = PipCompositeParams(
        pip_skip_min=0.0,
        pip_skip_max=0.0,
        pip_composite_mode="split_screen",
        pip_composite_split_orientation="horizontal",
    )

    plan = plan_pip_composite(_context(width=2, height=2), params)

    graph = plan.filter_complex or ""
    assert "[1:v]scale=2:2:" in graph
    assert "[vin]scale=2:2:" in graph
    assert "hstack=inputs=2,scale=2:2:" in graph
    assert plan.applied_effects[0].params["geometry"] == [2, 2]


def test_pip_missing_background_is_an_explicit_skip(monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing background pool is reported, not hidden."""
    _fake_background(monkeypatch, None)
    params = PipCompositeParams(pip_skip_min=0.0, pip_skip_max=0.0)

    plan = plan_pip_composite(_context(), params)

    entry = plan.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "asset_missing"
    assert plan.extra_inputs == ()


def test_pip_skip_normalizes_an_odd_frame(monkeypatch: pytest.MonkeyPatch) -> None:
    """A skipped pip stage still crops an odd frame to the even contract."""
    _fake_background(monkeypatch, None)
    params = PipCompositeParams(pip_skip_min=0.0, pip_skip_max=0.0)

    plan = plan_pip_composite(_context(width=321, height=240), params)

    assert plan.filter_complex == "[vin]crop=320:240[vout]"
    assert plan.applied_effects[0].applied is False


def test_background_prefers_the_canonical_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``bg_video.mp4`` wins over sorted fallback names."""
    root = tmp_path / "assets"
    pool = root / "backgrounds"
    pool.mkdir(parents=True)
    for name in ("bg_000.mp4", "bg_video.mp4", "bg_zzz.mp4"):
        (pool / name).write_bytes(b"fake")
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(root))
    record = _record("backgrounds/bg_video.mp4")
    monkeypatch.setattr(
        "video_uniq_engine.effects.config._load",
        lambda path, asset_id: AssetRecord(
            path=path,
            asset_id=asset_id,
            sha256="b" * 64,
            info=record.info,
        ),
    )

    choice = choose_asset(
        "backgrounds",
        rng=random.Random(1),
        preferred="bg_video.mp4",
        prefix="bg_",
        randomize=False,
    )

    assert choice.asset is not None
    assert choice.asset.asset_id == "backgrounds/bg_video.mp4"


def test_ghost_draws_an_unset_mode() -> None:
    """An unset mode is drawn from the typed pool and manifested."""
    params = GhostCompositeParams(
        ghost_composite_skip_min=0.0,
        ghost_composite_skip_max=0.0,
    )

    plan = plan_ghost_composite(_context(), params)

    assert plan.applied_effects[0].params["mode"] in params.ghost_composite_mode_pool


@pytest.mark.parametrize(
    ("position", "coords"),
    [
        ("center", "80:60"),
        ("top_left", "0:0"),
        ("top_right", "160:0"),
        ("bottom_left", "0:120"),
        ("bottom_right", "160:120"),
    ],
)
def test_pip_positions_map_to_inset_coordinates(
    monkeypatch: pytest.MonkeyPatch,
    position: str,
    coords: str,
) -> None:
    """Every donor position keeps a non-negative inset corner."""
    _fake_background(monkeypatch, _record("backgrounds/bg.mp4"))
    params = PipCompositeParams(
        pip_skip_min=0.0,
        pip_skip_max=0.0,
        pip_composite_mode="pip",
        pip_composite_position=position,  # type: ignore[arg-type]
        pip_scale_min=0.5,
        pip_scale_max=0.5,
    )

    plan = plan_pip_composite(_context(), params)

    assert plan.filter_complex is not None
    assert f"overlay={coords}:eof_action=pass" in plan.filter_complex
    assert plan.applied_effects[0].params["position"] == position


def test_pip_draws_a_split_orientation(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unset split orientation is drawn from the typed pool."""
    _fake_background(monkeypatch, _record("backgrounds/bg.mp4"))
    params = PipCompositeParams(
        pip_skip_min=0.0,
        pip_skip_max=0.0,
        pip_composite_mode="split_screen",
    )

    plan = plan_pip_composite(_context(), params)

    assert plan.filter_complex is not None
    assert plan.applied_effects[0].params["orientation"] in params.pip_split_orientation_pool
    assert plan.applied_effects[0].params["position"] is None


def test_pip_required_background_fails_preflight(monkeypatch: pytest.MonkeyPatch) -> None:
    """A profile that requires pip assets does not silently skip."""
    _fake_background(monkeypatch, None)
    params = PipCompositeParams(pip_skip_min=0.0, pip_skip_max=0.0, pip_require_asset=True)

    with pytest.raises(EngineError) as excinfo:
        plan_pip_composite(_context(), params)

    assert excinfo.value.code == "asset_required"


def test_pip_mode_includes_self_blur_without_changing_the_default_pool() -> None:
    """SELF-BLUR is opt-in, so the default pool keeps the asset RNG order."""
    params = PipCompositeParams()

    assert get_args(PipMode) == ("pip", "split_screen", "self_blur")
    assert params.pip_mode_pool == ("pip", "split_screen")
    assert params.pip_self_blur_zoom_min == 1.10
    assert params.pip_self_blur_zoom_max == 1.30
    assert params.pip_self_blur_blur_sigma_min == 30.0
    assert params.pip_self_blur_blur_sigma_max == 50.0
    assert params.pip_self_blur_scale_min == 0.85
    assert params.pip_self_blur_scale_max == 0.85


@pytest.mark.parametrize(
    "updates",
    [
        {"pip_self_blur_zoom_min": 0.99},
        {"pip_self_blur_zoom_max": 3.01},
        {"pip_self_blur_blur_sigma_min": -0.01},
        {"pip_self_blur_blur_sigma_max": 500.01},
        {"pip_self_blur_scale_min": 0.84},
        {"pip_self_blur_scale_max": 1.01},
        {"pip_self_blur_zoom_min": 1.4, "pip_self_blur_zoom_max": 1.2},
        {"pip_self_blur_blur_sigma_min": 60.0, "pip_self_blur_blur_sigma_max": 40.0},
        {"pip_self_blur_scale_min": 0.9, "pip_self_blur_scale_max": 0.86},
        {"pip_self_blur_zoom_min": float("nan")},
        {"pip_self_blur_blur_sigma_max": float("inf")},
        {"pip_self_blur_scale_min": float("-inf")},
    ],
)
def test_pip_self_blur_rejects_invalid_ranges(updates: dict[str, float]) -> None:
    """Bounds, inverted ranges and non-finite values fail at validation."""
    with pytest.raises(ValidationError):
        PipCompositeParams(**updates)


def test_pip_self_blur_uses_the_same_clip_without_assets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SELF-BLUR ignores skip, scale, position and asset requirements."""
    monkeypatch.delenv(ASSET_ROOTS_ENV, raising=False)
    monkeypatch.setattr(
        "video_uniq_engine.effects.pip_composite.background_choice",
        lambda *args, **kwargs: pytest.fail("self_blur must not choose an asset"),
    )
    params = PipCompositeParams(
        pip_composite_mode="self_blur",
        pip_dir="missing-backgrounds",
        pip_skip_min=1.0,
        pip_skip_max=1.0,
        pip_scale_min=0.2,
        pip_scale_max=0.2,
        pip_composite_position="top_left",
        pip_require_asset=True,
    )

    plan = plan_pip_composite(_context(width=1080, height=1920), params)

    graph = plan.filter_complex or ""
    assert graph.startswith("[vin]split=2[bgsrc][fgsrc]")
    assert "scale=" in graph and "force_original_aspect_ratio=increase" in graph
    assert "crop=1080:1920" in graph
    blur = re.search(r"gblur=sigma=([0-9.]+)", graph)
    assert blur is not None
    assert 30.0 <= float(blur.group(1)) <= 50.0
    assert "scale=918:1632:flags=bicubic" in graph
    assert "overlay=(main_w-overlay_w)/2:(main_h-overlay_h)/2" in graph
    assert graph.endswith("format=yuv420p[vout2]")
    assert "[1:v]" not in graph
    assert compose_filter((plan,), has_audio=True).count("[vout]") == 1
    assert "[vout2]" not in compose_filter((plan,), has_audio=True)
    assert plan.extra_inputs == ()
    assert plan.expected_duration == 2.0
    assert plan.qc_profile.temporal_mapping == "identity"
    assert plan.qc_profile.audio == "preserve"
    assert plan.qc_profile.output_color is not None
    assert plan.qc_profile.expected_geometry is not None
    assert (plan.qc_profile.expected_geometry.width, plan.qc_profile.expected_geometry.height) == (
        1080,
        1920,
    )

    entry = plan.applied_effects[0]
    assert entry.applied is True and entry.reason is None
    assert set(entry.params) == {"mode", "zoom", "blur_sigma", "scale", "geometry"}
    assert entry.params["mode"] == "self_blur"
    assert 1.10 <= entry.params["zoom"] <= 1.30
    assert 30.0 <= entry.params["blur_sigma"] <= 50.0
    assert entry.params["scale"] == 0.85
    assert entry.params["geometry"] == [1080, 1920]


def test_pip_self_blur_can_be_drawn_from_an_explicit_pool() -> None:
    """An explicit pool that only contains self_blur selects the source mode."""
    params = PipCompositeParams(pip_mode_pool=("self_blur",))

    plan = plan_pip_composite(_context(), params)

    assert plan.applied_effects[0].params["mode"] == "self_blur"
    assert plan.extra_inputs == ()


def test_pip_self_blur_clamps_blur_on_a_tiny_frame() -> None:
    """A tiny frame keeps the blur radius inside the smaller side."""
    params = PipCompositeParams(pip_composite_mode="self_blur")

    plan = plan_pip_composite(_context(width=4, height=4), params)

    graph = plan.filter_complex or ""
    assert "gblur=sigma=1.000000" in graph
    assert "scale=2:2:flags=bicubic" in graph
    assert "format=yuv420p[vout2]" in graph


def test_pip_self_blur_allows_scale_above_the_floor() -> None:
    """The schema accepts a stronger foreground up to a full frame."""
    params = PipCompositeParams(
        pip_composite_mode="self_blur",
        pip_self_blur_scale_min=0.9,
        pip_self_blur_scale_max=0.9,
    )

    plan = plan_pip_composite(_context(width=1080, height=1920), params)

    assert plan.applied_effects[0].params["scale"] == 0.9
    assert "scale=972:1728:flags=bicubic" in (plan.filter_complex or "")


def test_pip_self_blur_normalizes_an_odd_frame() -> None:
    """An odd source is normalized to its even geometry without a new format."""
    params = PipCompositeParams(pip_composite_mode="self_blur")

    plan = plan_pip_composite(_context(width=321, height=241), params)

    graph = plan.filter_complex or ""
    assert plan.applied_effects[0].params["geometry"] == [320, 240]
    assert "crop=320:240" in graph
    assert "scale=272:204:flags=bicubic" in graph


def _derived_context(*, copy_index: int, attempt: int) -> EffectContext:
    """Build a 1080x1920 context from the production seed derivation."""
    seed = derive_seed("a" * 64, "calibration/self-blur", "recipe-v1", copy_index, attempt)
    return _context(seed=seed, width=1080, height=1920)


def test_pip_self_blur_follows_seed_copy_and_attempt() -> None:
    """Equal tuples replay the graph; another copy or attempt redraws it."""
    params = PipCompositeParams(pip_composite_mode="self_blur")
    first = plan_pip_composite(_derived_context(copy_index=0, attempt=1), params)
    replay = plan_pip_composite(_derived_context(copy_index=0, attempt=1), params)
    other_copy = plan_pip_composite(_derived_context(copy_index=1, attempt=1), params)
    other_attempt = plan_pip_composite(_derived_context(copy_index=0, attempt=2), params)

    assert first.filter_complex == replay.filter_complex
    assert first.applied_effects[0].params == replay.applied_effects[0].params
    first_params = first.applied_effects[0].params
    for other in (other_copy, other_attempt):
        other_params = other.applied_effects[0].params
        assert (other_params["zoom"], other_params["blur_sigma"]) != (
            first_params["zoom"],
            first_params["blur_sigma"],
        )
        assert other_params["geometry"] == [1080, 1920]


def _plan(graph: str | None, inputs: tuple[AssetInput, ...] = ()) -> EffectPlan:
    """Build a minimal stage for composer tests."""
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=2.0,
        geometry=None,
        qc_profile=QcProfile(),
        applied_effects=(AppliedEffect(name="x", params={}, applied=True),),
        extra_inputs=inputs,
    )


def test_compose_rewrites_global_asset_inputs() -> None:
    """Each stage's local ``[1:v]`` becomes its own global input number."""
    plans = (
        _plan("[1:v]null[vout2]", (AssetInput(Path("a.mp4"), 1),)),
        _plan("[1:v]null[vout2]", (AssetInput(Path("b.mp4"), 1),)),
    )

    graph = compose_filter(plans, has_audio=True)

    assert graph.count("[1:v]null") == 1
    assert graph.count("[2:v]null") == 1
    assert "[vout2]" not in graph
    assert graph.endswith("[0:a:0]anull[aout]")


def test_compose_rewrites_two_asset_inputs_without_collisions() -> None:
    """Two local labels shift in one pass, so a rewritten label is not matched twice."""
    plans = (
        _plan("[1:v]null[vout2]", (AssetInput(Path("a.mp4"), 1),)),
        _plan(
            "[1:v][2:v]hstack[vout2]",
            (AssetInput(Path("b.mp4"), 1), AssetInput(Path("c.mp4"), 2)),
        ),
    )

    graph = compose_filter(plans, has_audio=False)

    assert "[2:v][3:v]hstack" in graph
    assert graph.count("[2:v]") == 1
    assert graph.count("[3:v]") == 1


def test_compose_chains_plain_compositing_and_plain_stages() -> None:
    """A plain stage feeds compositing, whose output feeds the trailing stage."""
    plans = (
        _plan("[vin]eq=contrast=1.1[vout]"),
        _plan(
            "[vin][1:v]overlay=0:0:eof_action=pass[vout2]",
            (AssetInput(Path("a.mp4"), 1),),
        ),
        _plan("[vin]hue=h=5[vout]"),
    )

    graph = compose_filter(plans, has_audio=True)

    assert "[vstage0][1:v]overlay=0:0:eof_action=pass[vstage1]" in graph
    assert "[vstage1]hue=h=5[vout]" in graph
    assert "[vout2]" not in graph and "[vstage2]" not in graph
    assert graph.endswith("[0:a:0]anull[aout]")


def test_compose_rejects_non_contiguous_asset_indices() -> None:
    """A plan cannot address an input that the render command will not add."""
    plans = (
        _plan(
            "[1:v]null[vout2]",
            (AssetInput(Path("a.mp4"), 1), AssetInput(Path("b.mp4"), 3)),
        ),
    )

    with pytest.raises(EngineError) as excinfo:
        compose_filter(plans, has_audio=False)

    assert excinfo.value.code == "invalid_effect"
