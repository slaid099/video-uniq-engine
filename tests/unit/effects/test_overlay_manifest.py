"""Unit tests for the external overlay manifest contract and deterministic pool."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from tests.unit.effects.test_compositing_effects import _context, _media, _record

from video_uniq_engine.effects.config import ASSET_ROOTS_ENV
from video_uniq_engine.effects.overlay import plan_overlay
from video_uniq_engine.effects.overlay_manifest import load_overlay_manifest
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.compositing_params import OverlayParams
from video_uniq_engine.schemas.media.assets import AssetRecord, OverlayAssetPool
from video_uniq_engine.schemas.media.overlay_manifest import (
    OverlayManifest,
    OverlayManifestEntry,
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_asset(root: Path, relative: str, data: bytes = b"video-bytes") -> tuple[Path, str]:
    path = root.joinpath(*Path(relative).parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path, _sha(data)


def _manifest(tmp_path: Path, entries: list[dict[str, Any]], **extra: Any) -> Path:
    payload = {"schema_version": 1, "overlays": entries, **extra}
    raw = json.dumps(payload, sort_keys=True)
    path = tmp_path / f"overlay-{_sha(raw.encode())[:8]}.json"
    path.write_text(raw, encoding="utf-8")
    return path


def _raw_manifest(tmp_path: Path, payload: dict[str, Any]) -> Path:
    raw = json.dumps(payload, sort_keys=True)
    path = tmp_path / f"raw-{_sha(raw.encode())[:8]}.json"
    path.write_text(raw, encoding="utf-8")
    return path


def _patch_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "video_uniq_engine.effects.config.probe_media",
        lambda path: dataclasses.replace(_media(), path=path),
    )


def _setup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    entries: list[tuple[str, str, bytes]],
    *,
    manifest_entries: list[dict[str, Any]] | None = None,
) -> tuple[Path, Path]:
    root = tmp_path / "assets"
    root.mkdir()
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(root))
    _patch_probe(monkeypatch)
    payload: list[dict[str, Any]] = []
    for overlay_id, relative, data in entries:
        _, digest = _write_asset(root, relative, data)
        payload.append({"id": overlay_id, "path": relative, "sha256": digest})
    manifest = _manifest(tmp_path, manifest_entries if manifest_entries is not None else payload)
    return root, manifest


def test_manifest_model_is_strict_and_rejects_duplicates() -> None:
    entry = OverlayManifestEntry(id="a", path="overlays/a.mp4", sha256="a" * 64)
    model = OverlayManifest(schema_version=1, overlays=(entry,))
    assert model.schema_version == 1
    with pytest.raises(ValueError):
        OverlayManifest.model_validate(
            {"schema_version": 1, "overlays": [entry.model_dump(), entry.model_dump()]}
        )
    with pytest.raises(ValueError):
        OverlayManifest.model_validate(
            {
                "schema_version": 1,
                "overlays": [
                    entry.model_dump(),
                    {**entry.model_dump(), "id": "b"},
                ],
            }
        )
    with pytest.raises(ValueError):
        OverlayManifest.model_validate({"schema_version": 1, "overlays": [], "extra": 1})
    with pytest.raises(ValueError):
        OverlayManifest.model_validate({"schema_version": 2, "overlays": [entry.model_dump()]})


def test_manifest_loads_sorted_pool_and_digest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, manifest = _setup(
        tmp_path,
        monkeypatch,
        [
            ("zeta", "overlays/zeta.webm", b"zeta"),
            ("alpha", "overlays/alpha.mp4", b"alpha"),
        ],
    )
    pool = load_overlay_manifest(manifest)
    assert [asset.asset_id for asset in pool.assets] == ["alpha", "zeta"]
    assert pool.manifest_sha256 == _sha(manifest.read_bytes())


def test_manifest_rejects_invalid_entries_before_render(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, manifest = _setup(
        tmp_path,
        monkeypatch,
        [("a", "overlays/a.mp4", b"a")],
    )
    cases = [
        ("missing manifest", tmp_path / "absent.json", "asset_invalid"),
        (
            "bad json",
            tmp_path / "bad.json",
            "asset_invalid",
        ),
        (
            "extra field",
            _manifest(
                tmp_path,
                [{"id": "a", "path": "overlays/a.mp4", "sha256": _sha(b"a"), "extra": 1}],
            ),
            "asset_invalid",
        ),
        (
            "empty overlays",
            _manifest(tmp_path, []),
            "asset_invalid",
        ),
        (
            "missing overlays",
            _raw_manifest(tmp_path, {"schema_version": 1}),
            "asset_invalid",
        ),
        (
            "missing schema_version",
            _raw_manifest(
                tmp_path,
                {"overlays": [{"id": "a", "path": "overlays/a.mp4", "sha256": _sha(b"a")}]},
            ),
            "asset_invalid",
        ),
        (
            "entry missing sha256",
            _raw_manifest(
                tmp_path,
                {"schema_version": 1, "overlays": [{"id": "a", "path": "overlays/a.mp4"}]},
            ),
            "asset_invalid",
        ),
        (
            "entry missing path",
            _raw_manifest(
                tmp_path,
                {"schema_version": 1, "overlays": [{"id": "a", "sha256": _sha(b"a")}]},
            ),
            "asset_invalid",
        ),
        (
            "entry missing id",
            _raw_manifest(
                tmp_path,
                {
                    "schema_version": 1,
                    "overlays": [{"path": "overlays/a.mp4", "sha256": _sha(b"a")}],
                },
            ),
            "asset_invalid",
        ),
        (
            "nul path",
            _manifest(
                tmp_path,
                [{"id": "a", "path": "overlays/a\x00.mp4", "sha256": _sha(b"a")}],
            ),
            "asset_invalid",
        ),
        (
            "absolute path",
            _manifest(
                tmp_path,
                [{"id": "a", "path": str(root / "overlays" / "a.mp4"), "sha256": _sha(b"a")}],
            ),
            "asset_invalid",
        ),
        (
            "parent path",
            _manifest(tmp_path, [{"id": "a", "path": "../a.mp4", "sha256": _sha(b"a")}]),
            "asset_invalid",
        ),
        (
            "double slash path",
            _manifest(tmp_path, [{"id": "a", "path": "overlays//a.mp4", "sha256": _sha(b"a")}]),
            "asset_invalid",
        ),
        (
            "dot segment path",
            _manifest(
                tmp_path,
                [{"id": "a", "path": "overlays/./a.mp4", "sha256": _sha(b"a")}],
            ),
            "asset_invalid",
        ),
        (
            "leading dot path",
            _manifest(tmp_path, [{"id": "a", "path": "./overlays/a.mp4", "sha256": _sha(b"a")}]),
            "asset_invalid",
        ),
        (
            "trailing slash path",
            _manifest(tmp_path, [{"id": "a", "path": "overlays/a.mp4/", "sha256": _sha(b"a")}]),
            "asset_invalid",
        ),
        (
            "duplicate path",
            _manifest(
                tmp_path,
                [
                    {"id": "a", "path": "overlays/a.mp4", "sha256": _sha(b"a")},
                    {"id": "b", "path": "overlays/a.mp4", "sha256": _sha(b"a")},
                ],
            ),
            "asset_invalid",
        ),
        (
            "bad extension",
            _manifest(tmp_path, [{"id": "a", "path": "overlays/a.txt", "sha256": _sha(b"a")}]),
            "asset_invalid",
        ),
        (
            "sha mismatch",
            _manifest(tmp_path, [{"id": "a", "path": "overlays/a.mp4", "sha256": "0" * 64}]),
            "asset_invalid",
        ),
        (
            "missing file",
            _manifest(tmp_path, [{"id": "a", "path": "overlays/missing.mp4", "sha256": "0" * 64}]),
            "asset_missing",
        ),
        (
            "duplicate id",
            _manifest(
                tmp_path,
                [
                    {"id": "a", "path": "overlays/a.mp4", "sha256": _sha(b"a")},
                    {"id": "a", "path": "overlays/z.webm", "sha256": _sha(b"z")},
                ],
            ),
            "asset_invalid",
        ),
    ]
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    for label, path, code in cases:
        with pytest.raises(EngineError) as excinfo:
            load_overlay_manifest(path)
        assert excinfo.value.code == code, label
    assert manifest.exists()


def test_manifest_validation_error_does_not_echo_input_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel = "SUPER-SECRET-TOKEN-VALUE"
    _setup(tmp_path, monkeypatch, [("a", "overlays/a.mp4", b"a")])
    manifest = _manifest(
        tmp_path,
        [{"id": "a", "path": "overlays/a.mp4", "sha256": _sha(b"a"), "secret": sentinel}],
    )
    with pytest.raises(EngineError) as excinfo:
        load_overlay_manifest(manifest)
    assert excinfo.value.code == "asset_invalid"
    assert sentinel not in str(excinfo.value)
    assert sentinel not in excinfo.value.message


def test_manifest_rejects_symlink_escape(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _ = _setup(tmp_path, monkeypatch, [("a", "overlays/a.mp4", b"a")])
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"outside")
    link = root / "overlays" / "escape.mp4"
    link.symlink_to(outside)
    manifest = _manifest(
        tmp_path,
        [{"id": "escape", "path": "overlays/escape.mp4", "sha256": _sha(b"outside")}],
    )
    with pytest.raises(EngineError) as excinfo:
        load_overlay_manifest(manifest)
    assert excinfo.value.code == "asset_invalid"


def test_manifest_rejects_symlink_loop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _ = _setup(tmp_path, monkeypatch, [("a", "overlays/a.mp4", b"a")])
    loop = root / "overlays" / "loop.mp4"
    loop.symlink_to(loop)
    manifest = _manifest(
        tmp_path,
        [{"id": "loop", "path": "overlays/loop.mp4", "sha256": _sha(b"a")}],
    )
    with pytest.raises(EngineError) as excinfo:
        load_overlay_manifest(manifest)
    assert excinfo.value.code == "asset_invalid"


def _pool(assets: list[str]) -> OverlayAssetPool:
    return OverlayAssetPool(
        manifest_sha256="f" * 64,
        assets=tuple(
            dataclasses.replace(_record(name), asset_id=name, sha256=(name[0] * 64))
            for name in assets
        ),
    )


def _overlay_params(**updates: Any) -> OverlayParams:
    params: dict[str, Any] = {
        "overlay_probability_min": 1.0,
        "overlay_probability_max": 1.0,
        "overlay_scale_min": 1.0,
        "overlay_scale_max": 1.0,
        "overlay_speed_min": 1.0,
        "overlay_speed_max": 1.0,
        "overlay_blend_mode_enabled": False,
        "overlay_position": "full",
    }
    params.update(updates)
    return OverlayParams(**params)


def _pool_context(profile_id: str, seed: int, pool: OverlayAssetPool):
    return dataclasses.replace(
        _context(seed=seed),
        profile_id=profile_id,
        overlay_pool=pool,
    )


def test_manifest_pool_selection_is_deterministic_by_profile_and_seed() -> None:
    pool = _pool(["overlays/b.mp4", "overlays/a.mp4", "overlays/c.mp4"])
    params = _overlay_params()
    first = plan_overlay(_pool_context("profile-a", 123, pool), params)
    second = plan_overlay(_pool_context("profile-a", 123, pool), params)
    assert first == second
    assert first.applied_effects[0].params["manifest_sha256"] == "f" * 64
    assert first.applied_effects[0].params["decision"] == "apply"
    assert first.applied_effects[0].params["asset_id"] in {
        "overlays/a.mp4",
        "overlays/b.mp4",
        "overlays/c.mp4",
    }
    picks = {
        plan_overlay(_pool_context(f"profile-{index}", 123, pool), params)
        .applied_effects[0]
        .params["asset_id"]
        for index in range(8)
    }
    assert len(picks) > 1


def test_manifest_pool_probability_skip_and_apply() -> None:
    pool = _pool(["overlays/a.mp4", "overlays/b.mp4"])
    always = _overlay_params(
        overlay_probability_min=1.0,
        overlay_probability_max=1.0,
    )
    applied = plan_overlay(_pool_context("profile-a", 5, pool), always)
    assert applied.applied_effects[0].applied is True
    assert applied.applied_effects[0].params["decision"] == "apply"
    never = _overlay_params(
        overlay_probability_min=0.0,
        overlay_probability_max=0.0,
    )
    skipped = plan_overlay(_pool_context("profile-a", 5, pool), never)
    entry = skipped.applied_effects[0]
    assert entry.applied is False
    assert entry.reason == "probability_skip"
    assert entry.params["decision"] == "skip"
    assert entry.params["manifest_sha256"] == "f" * 64
    assert entry.params["asset_id"] is None
    fractional = _overlay_params(
        overlay_probability_min=0.5,
        overlay_probability_max=0.5,
    )
    outcomes = {
        plan_overlay(_pool_context("profile-a", seed, pool), fractional)
        .applied_effects[0]
        .params["decision"]
        for seed in range(12)
    }
    assert outcomes == {"apply", "skip"}
    repeated = plan_overlay(_pool_context("profile-a", 0, pool), fractional)
    assert repeated == plan_overlay(_pool_context("profile-a", 0, pool), fractional)


def test_manifest_ignores_directory_contents(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, manifest = _setup(
        tmp_path,
        monkeypatch,
        [("a", "overlays/a.mp4", b"a")],
    )
    extra = root / "overlays" / "zzz.mp4"
    extra.write_bytes(b"zzz")
    pool = load_overlay_manifest(manifest)
    assert [asset.asset_id for asset in pool.assets] == ["a"]
    assert isinstance(pool.assets[0], AssetRecord)
