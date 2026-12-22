"""Live guard check on the real 12-video corpus (excluded from CI)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.cli import main
from video_uniq_engine.render.profiles import UNIQ_SEGMENT_SPEED_V1_ID

pytestmark = [pytest.mark.live, pytest.mark.integration]

_ROOT = Path(__file__).resolve().parents[3]
_MANIFEST = _ROOT / "calibration" / "corpus" / "manifest.json"
_CORPUS_ENV = "VIDEO_UNIQ_ENGINE_CORPUS_DIR"
_DEFAULT_CORPUS = Path("/home/openchamber/Videos/uniq-calibration")
_REQUIRED_PASS = (
    "audio_level",
    "black_frames",
    "crop",
    "duration",
    "flicker",
    "frame_rate",
    "frame_size",
    "freeze",
    "uniform_frames",
    "video_decode",
)


def _entries() -> list[dict[str, Any]]:
    """Load the committed corpus manifest entries."""
    document = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    return list(document["entries"])


def _corpus_root() -> Path:
    """Resolve the corpus directory from the environment or local default."""
    return Path(os.environ.get(_CORPUS_ENV, _DEFAULT_CORPUS))


@pytest.mark.parametrize("entry", _entries(), ids=lambda entry: str(entry["id"]))
def test_uniq_profile_passes_integrity_guard_on_corpus(
    entry: dict[str, Any],
    tmp_path: Path,
) -> None:
    """Every real corpus video renders with the integrity guard passing."""
    source = _corpus_root() / entry["path"]
    if not source.is_file():
        pytest.skip(f"live corpus source is absent: {source}")
    output = tmp_path / "output.mp4"
    result = tmp_path / "result.json"
    before = source.stat().st_mtime_ns

    code = main(
        [
            "render",
            "--input",
            str(source),
            "--output",
            str(output),
            "--profile",
            UNIQ_SEGMENT_SPEED_V1_ID,
            "--copy-index",
            "1",
            "--attempt",
            "1",
            "--seed",
            "42",
            "--result",
            str(result),
        ]
    )
    payload = json.loads(result.read_text(encoding="utf-8"))
    checks = {check["name"]: check for check in payload["qc"]["checks"]}

    assert code == 0, payload.get("error")
    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert output.is_file()
    assert source.stat().st_mtime_ns == before
    for name in _REQUIRED_PASS:
        assert checks[name]["status"] != "fail", (name, checks[name])
