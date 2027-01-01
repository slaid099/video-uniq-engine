"""Committed v0.3.0 admission: approval, ranges, size policy and frame format."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.baseline_common import (
    DEFAULT_APPROVALS_PATH,
    load_approvals,
    resolve_profiles,
)
from video_uniq_engine.render.channel_profiles import SLOT_OPTIONS
from video_uniq_engine.render.profile_family_data import FAMILIES
from video_uniq_engine.render.profiles import resolve_profile

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "calibration" / "reports" / "v0.3.0"
SUMMARY_JSON = REPORTS / "summary.json"
SUMMARY_MD = REPORTS / "summary.md"
EVIDENCE_JSON = REPORTS / "evidence.json"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.3.0.json"
V01_APPROVAL = ROOT / "calibration" / "approvals" / "v0.1.0.json"
V02_APPROVAL = ROOT / "calibration" / "approvals" / "v0.2.0.json"
SKILL = ROOT / ".opencode" / "skills" / "effect-admission" / "SKILL.md"
_MESSAGES = [
    "2° — нормально; 6° — уже многовато; предел визуально 3–4°",
    "2 градуса, т.е. самый слабый вариант берем",
    "Нормально, все нормальные варианты. Практически не отличается. По мне — всё заебись",
    "каша: шум и прямоугольники, человека нет; больше не рендерить и не показывать",
]
_FORBIDDEN = (
    "ssim",
    "psnr",
    "vmaf",
    "face_preservation",
    "face_crop",
    "/home/",
    ".mp4",
    "base64",
)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _approval() -> dict[str, Any]:
    return _load(APPROVAL)


def _visual() -> dict[str, Any]:
    return _approval()["visual_approval"]


def _ladders() -> dict[str, dict[str, Any]]:
    return {ladder["family_id"]: ladder for ladder in _visual()["ladders"]}


def _assert_forbidden(path: Path) -> None:
    text = path.read_text(encoding="utf-8").lower()
    for token in _FORBIDDEN:
        assert token not in text, (path.name, token)


def test_approval_hashes_reports_and_lists_every_approved_id() -> None:
    """The approval hashes the committed reports and names all v0.3 ids."""
    record = _approval()
    summary = _load(SUMMARY_JSON)
    assert record["status"] == "approved"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", record["date"])
    assert record["report"] == "calibration/reports/v0.3.0/summary.json"
    assert record["report_sha256"] == hashlib.sha256(SUMMARY_JSON.read_bytes()).hexdigest()
    assert record["report_markdown"] == "calibration/reports/v0.3.0/summary.md"
    assert record["report_markdown_sha256"] == hashlib.sha256(SUMMARY_MD.read_bytes()).hexdigest()
    family_ids = sorted(entry["id"] for entry in summary["families"])
    assert record["approved_family_ids"] == family_ids
    assert set(family_ids) <= {family.id for family in FAMILIES}
    profile_ids = sorted(entry["profile_id"] for entry in summary["profiles"])
    assert record["approved_profile_ids"] == profile_ids
    _assert_forbidden(APPROVAL)


def test_visual_approval_records_upper_bound_and_verbatim_verdicts() -> None:
    """The visual gate stores the upper-bound rule, 9:16 and exact messages."""
    visual = _visual()
    assert visual["date"] == "2026-12-28"
    assert visual["messages"] == _MESSAGES
    assert visual["range_semantics"] == {
        "verdict": "upper_bound",
        "range": "[engine_min, approved_max]",
        "below_allowed": True,
        "above_forbidden": True,
        "perebor": "lowers_upper_bound",
        "hernya": "rejects_effect",
        "exceptions": "only_if_user_names_separately",
        "applies_to": "all_current_and_future_effects_including_judge_update_cycles",
    }
    assert visual["frame_format"] == {"width": 1080, "height": 1920, "aspect": "9:16"}
    control = visual["control"]
    assert control["case_id"] == "control-max-slots"
    assert control["status"] == "rejected_by_user"
    assert control["verdict"] == "херня"
    assert control["rendered"] is False
    assert control["shown"] is False
    assert control["message"] == _MESSAGES[3]


def test_rotate_and_wobble_ladders_have_three_values_and_upper_bounds() -> None:
    """Both ladders keep 3 values; only the weak value is inside the bound."""
    ladders = _ladders()
    expected = {
        "family/rotate": (
            "rotate",
            4.0,
            [("weak", 2.0, "ок"), ("medium", 6.0, "перебор"), ("strong", 12.0, "перебор")],
            {"rotate_min": -180.0, "rotate_max": 4.0},
        ),
        "family/rotation-wobble": (
            "rotation_wobble",
            2.0,
            [("weak", 2.0, "ок"), ("medium", 5.0, "перебор"), ("strong", 10.0, "перебор")],
            {"rotation_wobble_depth_min": 0.0, "rotation_wobble_depth_max": 2.0},
        ),
    }
    families = {family.id: family for family in FAMILIES}
    for family_id, (effect, upper, values, accepted) in expected.items():
        ladder = ladders[family_id]
        assert ladder["effect"] == effect
        assert ladder["slot"] == "microgeometry"
        assert ladder["review_clip"] == "voice/53_02_04"
        assert ladder["frame_format"] == "1080x1920"
        assert ladder["format_check"] == "passed"
        assert ladder["upper_bound"] == upper
        assert ladder["accepted"] == accepted
        assert [value["label"] for value in ladder["values"]] == ["weak", "medium", "strong"]
        assert [
            (value["label"], value["value"], value["verdict"]) for value in ladder["values"]
        ] == values
        assert all(value["value"] > upper for value in ladder["values"][1:])
        assert ladder["size_check"]["cap_hit"] is False
        assert ladder["size_check"]["status"] == "passed"
        params = families[family_id].effects[0].params
        assert {key: params[key] for key in accepted} == accepted


def test_self_blur_ladder_replaces_invalid_asset_album() -> None:
    """SELF-BLUR is accepted without assets; album 1938 stays invalid."""
    visual = _visual()
    ladder = _ladders()["family/pip-composite"]
    assert ladder["effect"] == "pip_composite"
    assert ladder["slot"] == "overlay"
    assert ladder["mode"] == "self_blur"
    assert ladder["upper_bound"] == 0.85
    assert ladder["accepted"] == {
        "pip_self_blur_scale_min": 0.85,
        "pip_self_blur_scale_max": 0.85,
        "pip_self_blur_zoom_min": 1.1,
        "pip_self_blur_zoom_max": 1.3,
        "pip_self_blur_blur_sigma_min": 30.0,
        "pip_self_blur_blur_sigma_max": 50.0,
    }
    values = ladder["values"]
    assert [value["label"] for value in values] == ["weak", "weak", "weak"]
    assert len({value["case_id"] for value in values}) == 3
    assert len({value["seed"] for value in values}) == 3
    assert all(1.1 <= value["zoom"] <= 1.3 for value in values)
    assert all(30.0 <= value["blur_sigma"] <= 50.0 for value in values)
    assert all(value["scale"] == 0.85 for value in values)
    family = next(family for family in FAMILIES if family.id == "family/pip-composite")
    params = family.effects[0].params
    assert params["pip_composite_mode"] == "self_blur"
    assert params["pip_require_asset"] is False
    assert params["pip_self_blur_scale_min"] == params["pip_self_blur_scale_max"] == 0.85
    assert {effect.name for effect in family.effects} == {"pip_composite"}
    assert "pip_dir" not in params
    profile = resolve_profile("calib/pip-composite-38")
    assert {effect.name for effect in profile.effects} == {"pip_composite"}
    previous = visual["previous_asset_album"]
    assert previous["message_id"] == 1938
    assert previous["status"] == "invalid"
    assert previous["shown"] is False
    assert previous["album_repeated"] is False
    assert 0.55 not in ladder["accepted"].values()
    assert 0.1 not in ladder["accepted"].values()


def test_size_policy_rejects_oversize_and_checks_accepted_effects() -> None:
    """Brightness oversize is rejected and accepted effects stay below L."""
    visual = _visual()
    summary = _load(SUMMARY_JSON)
    evidence = _load(EVIDENCE_JSON)
    assert visual["size_policy"] == summary["size_policy"] == evidence["size_policy"]
    assert visual["size_rejections"] == summary["size_rejections"] == evidence["size_rejections"]
    policy = visual["size_policy"]
    assert policy["limit_formula"] == "min(max_output_bytes, 2 * source_size_bytes)"
    assert policy["max_output_bytes"] == 50_000_000
    assert policy["max_output_bytes_source"] == "default"
    assert policy["limit_bytes"] == min(policy["max_output_bytes"], 2 * policy["source_size_bytes"])
    rejection = visual["size_rejections"][0]
    assert rejection["effect"] == "brightness_flicker"
    assert rejection["status"] == "rejected_by_size"
    assert rejection["files_deleted"] is True
    assert rejection["shown"] is False
    assert "verdict" not in rejection
    assert rejection["actual_sizes_bytes"] == {
        "weak": 66159995,
        "medium": 119424553,
        "strong": 127955375,
    }
    assert all(size >= policy["limit_bytes"] for size in rejection["actual_sizes_bytes"].values())
    approval_checks = [
        {key: value for key, value in check.items() if key != "verdict"}
        for check in visual["size_checks"]
    ]
    assert approval_checks == summary["size_checks"]
    evidence_checks = [
        {key: value for key, value in check.items() if key != "upper_bound"}
        for check in summary["size_checks"]
    ]
    assert evidence_checks == evidence["size_checks"]
    checks = {check["effect"]: check for check in visual["size_checks"]}
    assert set(checks) == {"rotate", "rotation_wobble", "pip_composite"}
    assert [checks[name]["upper_bound"] for name in checks] == [4.0, 2.0, 0.85]
    assert checks["pip_composite"]["verdict"] == "ок"
    for check in checks.values():
        assert check["status"] == "passed"
        assert check["cap_hit"] is False
        assert check["shown"] is True
        assert all(size < check["limit_bytes"] for size in check["actual_sizes_bytes"].values())


def test_format_policy_keeps_vertical_frame_and_rejects_changers() -> None:
    """9:16 1080x1920 is enforced; format-changing effects stay rejected."""
    summary = _load(SUMMARY_JSON)
    visual = _visual()
    assert summary["frame_format"] == visual["frame_format"]
    assert "9:16" in summary["format_policy"]
    assert "1080x1920" in summary["format_policy"]
    rejections = {entry["effect"]: entry for entry in visual["format_rejections"]}
    assert set(rejections) == {"aspect_ratio_fill", "pad"}
    assert rejections["aspect_ratio_fill"]["status"] == "rejected_by_user"
    assert rejections["aspect_ratio_fill"]["shown"] is True
    assert rejections["pad"]["status"] == "rejected_format"
    assert rejections["pad"]["shown"] is False
    assert "1080x1600/1080x1300/1080x1080" in rejections["aspect_ratio_fill"]["reason"]
    assert "1086x1926/1120x1960/1180x2020" in rejections["pad"]["reason"]
    effects = {effect.name for family in FAMILIES for effect in family.effects}
    options = {option for values in SLOT_OPTIONS.values() for option in values}
    for effect in ("aspect_ratio_fill", "pad", "brightness_flicker", "audio_replace"):
        assert effect not in effects
        assert not any(effect.replace("_", "-") in option for option in options)


def test_default_approvals_point_at_v060_and_history_stays_loadable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The default is v0.7.0; v0.1.0, v0.2.0 and v0.3.0 load through explicit paths."""
    assert Path("calibration/approvals/v0.7.0.json") == DEFAULT_APPROVALS_PATH
    monkeypatch.chdir(ROOT)
    record = _load(ROOT / DEFAULT_APPROVALS_PATH)
    loaded = load_approvals(DEFAULT_APPROVALS_PATH)
    assert loaded == record["approved_profile_ids"]
    assert resolve_profiles([loaded[0]], DEFAULT_APPROVALS_PATH) == [loaded[0]]
    for path in (V01_APPROVAL, V02_APPROVAL, APPROVAL):
        record = _load(path)
        summary = _load(ROOT / record["report"])
        assert load_approvals(path) == record["approved_profile_ids"]
        frozen = {entry["profile_id"] for entry in summary["profiles"]}
        assert set(record["approved_profile_ids"]) == frozen


def test_skill_documents_admission_rules() -> None:
    """The admission skill states the upper-bound, 9:16, size and SELF-BLUR rules."""
    text = SKILL.read_text(encoding="utf-8")
    required = (
        "## Правило вердикта: верхний предел диапазона",
        "## Формат кадра 9:16",
        "## Политика размера",
        "## SELF-BLUR",
        "[engine_min, approved_max]",
        "1080x1920",
        "min(max_output_bytes, 2 * source_size_bytes)",
        "50_000_000",
        "pip_require_asset=false",
        "scale `0.85`",
        "1938",
        "INVALID",
    )
    for snippet in required:
        assert snippet in text, snippet
    assert "4–6" not in text
