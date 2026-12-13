"""Integration tests for profiles that chain effects across stages."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.integration.render.wave_helpers import (
    qcheck,
    read_result,
    register_chain,
    render,
)

from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration


def test_chained_crop_and_camera_jitter_render(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A preserving effect plans against the crop output, not the source."""
    profile = register_chain(
        monkeypatch,
        [("crop", {}), ("camera_jitter", {})],
    )
    output = tmp_path / "chain-crop-jitter.mp4"
    result = tmp_path / "chain-crop-jitter.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)
    rendered = probe_media(output)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert rendered.width < 320
    assert rendered.height < 240
    assert rendered.width % 2 == 0 and rendered.height % 2 == 0
    assert qcheck(payload, "frame_size")["status"] == "pass"
