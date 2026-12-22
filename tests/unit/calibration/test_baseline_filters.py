"""Unit tests for category filtering in baseline renders-dir mode."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.unit.calibration.baseline_support import (
    approvals,
    manifest,
    outcome,
    render_item,
    verdict,
)

from video_uniq_engine.calibration.baseline import run_baseline
from video_uniq_engine.calibration.baseline_judge import JudgeOutcome
from video_uniq_engine.exceptions import EngineError


def _passing_judge(*args: Any, **kwargs: Any) -> JudgeOutcome:
    """Return a passed verdict for any comparison."""
    return outcome(verdict(passed=True))


def test_filtered_category_failures_do_not_fail_selected_category(tmp_path: Path) -> None:
    """Failures and report ok=false for another category do not fail voice."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4"), ("music", "b.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    items = [render_item(renders, "voice/a", "calib/a", 0)]
    report = {
        "ok": False,
        "items": items,
        "failures": [
            {
                "video_id": "music/b",
                "profile": "calib/a",
                "attempt": 0,
                "step": "render",
                "error": {"code": "render_failed", "message": "music failed"},
            }
        ],
    }
    (renders / "report.json").write_text(json.dumps(report), encoding="utf-8")
    result = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/a"]),
        copies=1,
        category="voice",
        renders_dir=renders,
        judge=_passing_judge,
    )
    assert result["ok"] is True
    assert result["errors"] == []
    assert result["totals"]["render_errors"] == 0


def test_filtered_category_broken_item_is_skipped_before_validation(tmp_path: Path) -> None:
    """Broken renders for another category are skipped without validation errors."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4"), ("music", "b.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    items = [render_item(renders, "voice/a", "calib/a", 0)]
    items.append(
        {
            "video_id": "music/b",
            "profile": "unknown/profile",
            "output": "outputs/missing.mp4",
            "result": "../outside.json",
        }
    )
    (renders / "report.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    result = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/a"]),
        copies=1,
        category="voice",
        renders_dir=renders,
        judge=_passing_judge,
    )
    assert result["ok"] is True
    assert len(result["items"]) == 1
    assert result["items"][0]["video_id"] == "voice/a"


def test_failure_for_unselected_profile_is_filtered_with_profiles(tmp_path: Path) -> None:
    """Failures for profiles excluded by --profiles do not fail the baseline."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    items = [render_item(renders, "voice/a", "calib/a", 0)]
    report = {
        "ok": False,
        "items": items,
        "failures": [
            {
                "video_id": "voice/a",
                "profile": "calib/b",
                "attempt": 0,
                "step": "render",
                "error": {"code": "render_failed", "message": "b failed"},
            }
        ],
    }
    (renders / "report.json").write_text(json.dumps(report), encoding="utf-8")
    result = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/a", "calib/b"]),
        profiles=["calib/a"],
        copies=1,
        renders_dir=renders,
        judge=_passing_judge,
    )
    assert result["ok"] is True
    assert result["errors"] == []
    assert result["filters"]["profiles"] == ["calib/a"]


@pytest.mark.parametrize("profile", ["", None, "unknown/profile"])
def test_failure_with_invalid_profile_is_rejected(tmp_path: Path, profile: Any) -> None:
    """Empty or unknown failure profiles raise renders_invalid."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    items = [render_item(renders, "voice/a", "calib/a", 0)]
    report = {
        "ok": False,
        "items": items,
        "failures": [
            {
                "video_id": "voice/a",
                "profile": profile,
                "attempt": 0,
                "step": "render",
                "error": {"code": "render_failed", "message": "bad profile"},
            }
        ],
    }
    (renders / "report.json").write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            corpus_manifest,
            tmp_path / "corpus",
            tmp_path / "out",
            approvals_path=approvals(tmp_path, ["calib/a"]),
            copies=1,
            renders_dir=renders,
            judge=_passing_judge,
        )
    assert excinfo.value.code == "renders_invalid"


def test_filtered_split_selects_only_matching_entries(tmp_path: Path) -> None:
    """The split filter selects heldout entries and intersects with category."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4"), ("music", "b.mp4")])
    data = corpus_manifest.model_dump(mode="json")
    data["entries"][1]["split"] = "heldout"
    corpus_manifest = type(corpus_manifest).model_validate(data)
    renders = tmp_path / "renders"
    renders.mkdir()
    items = [
        render_item(renders, "voice/a", "calib/a", 0),
        render_item(renders, "music/b", "calib/a", 0),
    ]
    (renders / "report.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    result = run_baseline(
        corpus_manifest,
        tmp_path / "corpus",
        tmp_path / "out",
        approvals_path=approvals(tmp_path, ["calib/a"]),
        copies=1,
        category="music",
        split="heldout",
        renders_dir=renders,
        judge=_passing_judge,
    )
    assert result["ok"] is True
    assert result["filters"]["split"] == "heldout"
    assert result["filters"]["category"] == "music"
    assert [item["video_id"] for item in result["items"]] == ["music/b"]


def test_unfiltered_unknown_video_still_raises(tmp_path: Path) -> None:
    """Unknown manifest videos still fail even before profile validation."""
    corpus_manifest = manifest(tmp_path, [("voice", "a.mp4")])
    renders = tmp_path / "renders"
    renders.mkdir()
    item = render_item(renders, "voice/a", "calib/a", 0)
    item["video_id"] = "voice/unknown"
    (renders / "report.json").write_text(json.dumps({"items": [item]}), encoding="utf-8")
    with pytest.raises(EngineError) as excinfo:
        run_baseline(
            corpus_manifest,
            tmp_path / "corpus",
            tmp_path / "out",
            approvals_path=approvals(tmp_path, ["calib/a"]),
            copies=1,
            renders_dir=renders,
            judge=_passing_judge,
        )
    assert excinfo.value.code == "renders_invalid"
