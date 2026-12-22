"""Unit tests for calibration manifest loading and corpus verification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.cli import main
from video_uniq_engine.calibration.corpus import load_manifest, verify_corpus
from video_uniq_engine.exceptions import EngineError


def _entry(
    entry_id: str,
    category: str,
    relative_path: str,
    payload: bytes,
) -> dict[str, Any]:
    """Build one manifest entry from exact file bytes."""
    return {
        "id": entry_id,
        "path": relative_path,
        "category": category,
        "has_text": True,
        "duration_s": 5.0,
        "width": 1080,
        "height": 1920,
        "fps": 24.0,
        "audio": True,
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def _write_corpus(tmp_path: Path) -> tuple[Path, Path, dict[str, Any]]:
    """Create two corpus files and a matching manifest document."""
    corpus = tmp_path / "corpus"
    voice = corpus / "videos" / "voice" / "one.mp4"
    music = corpus / "videos" / "music" / "two.mp4"
    voice.parent.mkdir(parents=True)
    music.parent.mkdir(parents=True)
    voice_bytes = b"voice-video-bytes"
    music_bytes = b"music-video-bytes"
    voice.write_bytes(voice_bytes)
    music.write_bytes(music_bytes)
    manifest = {
        "schema_version": 1,
        "entries": [
            _entry("voice/one", "voice", "videos/voice/one.mp4", voice_bytes),
            _entry("music/two", "music", "videos/music/two.mp4", music_bytes),
        ],
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return manifest_path, corpus, manifest


def test_manifest_split_defaults_to_tune_and_rejects_invalid(tmp_path: Path) -> None:
    """Missing split defaults to tune; explicit values validate; junk is rejected."""
    manifest_path, corpus, manifest = _write_corpus(tmp_path)
    loaded = load_manifest(manifest_path)
    assert [entry.split for entry in loaded.entries] == ["tune", "tune"]

    manifest["entries"][0]["split"] = "heldout"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert load_manifest(manifest_path).entries[0].split == "heldout"

    manifest["entries"][0]["split"] = "test"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(EngineError) as invalid:
        load_manifest(manifest_path)
    assert invalid.value.code == "invalid_manifest"
    assert verify_corpus(loaded, corpus)["ok"] is True


def test_load_manifest_and_verify_valid_corpus(tmp_path: Path) -> None:
    """A matching manifest verifies all files and reports category counts."""
    manifest_path, corpus, _ = _write_corpus(tmp_path)

    manifest = load_manifest(manifest_path)
    summary = verify_corpus(manifest, corpus)

    assert summary["ok"] is True
    assert summary["checked"] == 2
    assert summary["verified"] == 2
    assert summary["categories"] == {"voice": 1, "music": 1}
    assert summary["mismatches"] == []
    assert [row["path"] for row in summary["files"]] == [
        "videos/music/two.mp4",
        "videos/voice/one.mp4",
    ]
    assert all(row["ok"] for row in summary["files"])


def test_verify_reports_extra_files_as_warnings(tmp_path: Path) -> None:
    """An extra file outside the manifest never fails verification."""
    manifest_path, corpus, _ = _write_corpus(tmp_path)
    extra = corpus / "videos" / "music" / "extra.mp4"
    extra.write_bytes(b"extra")

    summary = verify_corpus(load_manifest(manifest_path), corpus)

    assert summary["ok"] is True
    assert summary["extra_files"] == ["videos/music/extra.mp4"]
    assert summary["warnings"] == [{"code": "extra_file", "path": "videos/music/extra.mp4"}]


def test_verify_detects_missing_and_sha_mismatch(tmp_path: Path) -> None:
    """Missing files and changed contents are explicit mismatches."""
    manifest_path, corpus, _ = _write_corpus(tmp_path)
    (corpus / "videos" / "voice" / "one.mp4").unlink()
    changed = corpus / "videos" / "music" / "two.mp4"
    changed.write_bytes(b"x" * len(b"music-video-bytes"))  # same length, different digest

    summary = verify_corpus(load_manifest(manifest_path), corpus)

    assert summary["ok"] is False
    assert summary["verified"] == 0
    reasons = {row["path"]: row["reason"] for row in summary["mismatches"]}
    assert reasons == {
        "videos/music/two.mp4": "sha256_mismatch",
        "videos/voice/one.mp4": "missing_file",
    }


def test_verify_detects_byte_mismatch_before_hashing(tmp_path: Path) -> None:
    """A size mismatch has its own reason without needing a digest match."""
    manifest_path, corpus, _ = _write_corpus(tmp_path)
    (corpus / "videos" / "music" / "two.mp4").write_bytes(b"short")

    summary = verify_corpus(load_manifest(manifest_path), corpus)

    mismatch = next(row for row in summary["mismatches"] if row["category"] == "music")
    assert mismatch["reason"] == "bytes_mismatch"
    assert mismatch["bytes"] == 5


def test_load_manifest_rejects_broken_json_and_missing_file(tmp_path: Path) -> None:
    """Broken JSON, missing documents and invalid schema produce clear codes."""
    broken = tmp_path / "broken.json"
    broken.write_text("{not-json", encoding="utf-8")
    with pytest.raises(EngineError) as invalid:
        load_manifest(broken)
    assert invalid.value.code == "invalid_manifest"

    with pytest.raises(EngineError) as missing:
        load_manifest(tmp_path / "missing.json")
    assert missing.value.code == "manifest_not_found"

    duplicate = tmp_path / "duplicate.json"
    manifest = {
        "schema_version": 1,
        "entries": [
            _entry("same", "voice", "videos/voice/one.mp4", b"a"),
            _entry("same", "music", "videos/music/two.mp4", b"b"),
        ],
    }
    duplicate.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(EngineError) as duplicated:
        load_manifest(duplicate)
    assert duplicated.value.code == "invalid_manifest"


def test_verify_cli_exits_zero_and_prints_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The verify command prints the JSON summary and exits 0 when valid."""
    manifest_path, corpus, _ = _write_corpus(tmp_path)

    code = main(
        [
            "verify",
            "--manifest",
            str(manifest_path),
            "--corpus-dir",
            str(corpus),
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["ok"] is True
    assert payload["checked"] == 2
    assert payload["categories"] == {"voice": 1, "music": 1}


def test_verify_cli_exits_one_on_mismatch_and_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A mismatched file or missing manifest exits 1 with a clear JSON error."""
    manifest_path, corpus, _ = _write_corpus(tmp_path)
    (corpus / "videos" / "voice" / "one.mp4").write_bytes(b"x")
    mismatch_code = main(
        [
            "verify",
            "--manifest",
            str(manifest_path),
            "--corpus-dir",
            str(corpus),
        ]
    )
    mismatch = json.loads(capsys.readouterr().out)
    assert mismatch_code == 1
    assert mismatch["ok"] is False
    assert mismatch["mismatches"][0]["reason"] in {"bytes_mismatch", "sha256_mismatch"}

    missing_code = main(
        [
            "verify",
            "--manifest",
            str(tmp_path / "missing.json"),
            "--corpus-dir",
            str(corpus),
        ]
    )
    missing = json.loads(capsys.readouterr().out)
    assert missing_code == 1
    assert missing["error"]["code"] == "manifest_not_found"
