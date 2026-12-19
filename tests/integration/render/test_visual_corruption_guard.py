"""Integration test: calibrated visual thresholds still reject corrupted output."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import BaseModel
from tests.integration.render.wave_helpers import read_result, register_effect, render

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.schemas.effect.models import EffectContext, EffectPlan

pytestmark = pytest.mark.integration


def test_corrupted_visual_effect_render_fails_qc_and_publishes_nothing(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Calibrated per-effect floors catch a corrupted picture instead of passing it."""
    definition = EFFECT_REGISTRY["brightness"]
    original = definition.planner

    def corrupted(context: EffectContext, params: BaseModel) -> EffectPlan:
        plan = original(context, params)
        return replace(
            plan,
            filter_complex=(
                "[vin]scale=4:3,scale=320:240:flags=neighbor,noise=alls=100:allf=t+u[vout]"
            ),
        )

    monkeypatch.setitem(
        EFFECT_REGISTRY,
        "brightness",
        replace(definition, planner=corrupted),
    )
    profile = register_effect(
        monkeypatch,
        "brightness",
        {},
        profile_id="test/corrupted-brightness",
    )
    output = tmp_path / "corrupted.mp4"
    result = tmp_path / "corrupted.json"

    assert render(synthetic_source, output, result, profile) == 1
    payload = read_result(result)
    checks = {check["name"]: check for check in payload["qc"]["checks"]}

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "qc_failed"
    assert payload["error"]["step"] == "qc"
    assert payload["qc"]["passed"] is False
    assert checks["ssim"]["status"] == "fail"
    assert checks["psnr"]["status"] == "fail"
    assert checks["ssim"]["metrics"]["ssim_min"] == 0.65
    assert checks["psnr"]["metrics"]["psnr_min"] == pytest.approx(13.9)
    assert not output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []
