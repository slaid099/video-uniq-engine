"""Committed v0.3.0 solo ladder case and evidence invariants."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.cases import build_case_profile, load_cases
from video_uniq_engine.schemas.qc.models import DEFAULT_MAX_OUTPUT_BYTES

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.3.0"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.3.0"
_LADDERS = _CASES / "ladders.json"
_SELF_BLUR = _CASES / "self-blur.json"
_PROBE = _REPORTS / "probe.json"
_EVIDENCE_JSON = _REPORTS / "evidence.json"
_EVIDENCE_MD = _REPORTS / "evidence.md"
_REVIEW_CLIP = "voice/53_02_04"
_SELF_BLUR_IDS = ("self-blur-weak-1", "self-blur-weak-2", "self-blur-weak-3")
_FAILURE_CODES = {"video_fingerprint_match", "audio_fingerprint_match"}
_LABELS = ("weak", "medium", "strong")
_SLOTS = {
    "aspect_ratio_fill": "microgeometry",
    "audio_replace": "audio",
    "brightness_flicker": "color",
    "curves": "color",
    "pad": "microgeometry",
    "pip_composite": "overlay",
    "rotate": "microgeometry",
    "rotation_wobble": "microgeometry",
}
_PARAMETERS = {
    "aspect_ratio_fill": "target_height",
    "audio_replace": "audio_replace_probability",
    "brightness_flicker": "brightness_flicker_amplitude",
    "curves": "curves_probability",
    "pad": "pad",
    "pip_composite": "pip_scale",
    "rotate": "rotate",
    "rotation_wobble": "rotation_wobble_depth",
}
_DESCENDING_STRENGTH = {"aspect_ratio_fill", "pip_composite"}
_FORBIDDEN_TOKENS = (
    "ssim",
    "psnr",
    "vmaf",
    "face_preservation",
    "face_crop",
    "similarity",
    "score",
    "threshold",
    "control",
    "spot_check",
    "contact_sheets",
    "/home/",
    "/tmp/",
    ".mp4",
    "base64",
)
_FORBIDDEN_KEYS = ("control", "control_max_slots", "spot_check", "contact_sheets")
_ABSOLUTE_PATH = re.compile(r"(?<![\w$-])/(?:home|tmp|var|mnt|opt|usr)/")
_VERDICT = "ок / перебор / херня"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _solo_probe_cases() -> list[dict[str, Any]]:
    probe = _load(_PROBE)
    return [case for case in probe["cases"] if case["kind"] == "solo" and case["candidate"] is True]


def _solo_probe_ids() -> set[str]:
    return {case["case_id"] for case in _solo_probe_cases()}


def _ladder_cases() -> dict[str, Any]:
    return {case.id: case for case in load_cases(_LADDERS)}


def _walk(value: Any) -> list[Any]:
    seen = [value]
    if isinstance(value, dict):
        for item in value.values():
            seen.extend(_walk(item))
    elif isinstance(value, list):
        for item in value:
            seen.extend(_walk(item))
    return seen


def _parameter_value(params: dict[str, Any], parameter: str) -> float | int:
    if parameter in params:
        return params[parameter]
    assert f"{parameter}_min" in params and f"{parameter}_max" in params
    assert params[f"{parameter}_min"] == params[f"{parameter}_max"]
    return params[f"{parameter}_min"]


def test_ladders_are_solo_probe_candidates_with_three_fixed_endpoints() -> None:
    """Ladders cover exactly the solo probe candidates with three fixed endpoints."""
    cases = _ladder_cases()
    assert len(cases) == 3 * len(_solo_probe_ids())
    assert len(cases) <= 24
    assert not (_CASES / "control.json").exists()
    assert not (_CASES / "control-max-slots.json").exists()

    effects = {case.effects[0].name for case in cases.values()}
    assert effects == {case["effects"][0] for case in _solo_probe_cases()}
    grouped: dict[str, dict[str, Any]] = {effect: {} for effect in effects}
    for case_id, case in cases.items():
        assert case.attempts == (0,), case_id
        assert len(case.effects) == 1, case_id
        effect = case.effects[0]
        assert effect.name in _SLOTS, case_id
        assert case_id.startswith(f"ladder-{effect.name.replace('_', '-')}-"), case_id
        label = case_id.rsplit("-", 1)[-1]
        assert label in _LABELS, case_id
        grouped[effect.name][label] = case
        build_case_profile(case)

        params = dict(effect.params)
        text = json.dumps(params)
        assert "/" not in text and ".mp4" not in text
        for name in params:
            if name.endswith("_min"):
                assert name.removesuffix("_min") + "_max" in params, case_id
            if name.endswith("_max"):
                assert name.removesuffix("_max") + "_min" in params, case_id
        parameter = _PARAMETERS[effect.name]
        assert parameter in params or f"{parameter}_min" in params, case_id

    for effect_name, labels in grouped.items():
        assert set(labels) == set(_LABELS), effect_name
        values = [
            _parameter_value(labels[label].effects[0].params, _PARAMETERS[effect_name])
            for label in _LABELS
        ]
        if effect_name in _DESCENDING_STRENGTH:
            assert values[0] > values[1] > values[2], effect_name
        else:
            assert values[0] < values[1] < values[2], effect_name
        if effect_name == "pip_composite":
            assert values[0] < 1.0


def test_evidence_declares_one_review_clip_and_the_three_value_ladders() -> None:
    """Evidence uses the compact one-clip, three-value, rejected and album contract."""
    evidence = _load(_EVIDENCE_JSON)
    assert evidence["version"] == "v0.3.0"
    assert evidence["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert evidence["split"] == "tune"
    assert evidence["review_clip"] == _REVIEW_CLIP
    assert evidence["status"] in {"ready", "no_candidates"}
    for key in (
        "probe",
        "ladders",
        "rejected_effects",
        "album",
        "external",
        "rerun_commands",
    ):
        assert key in evidence, key
    assert evidence["probe"]["path"] == "calibration/reports/v0.3.0/probe.json"
    assert evidence["probe"]["judge_version"]
    assert evidence["probe"]["totals"]["comparisons"] >= 0
    assert set(evidence["probe"]["solo_candidate_case_ids"]) == _solo_probe_ids()
    assert evidence["external"]["content_id_judge_version"] == evidence["probe"]["judge_version"]
    assert evidence["rerun_commands"]

    if evidence["status"] == "no_candidates":
        assert evidence["ladders"] == []
        assert evidence["rejected_effects"] == []
        assert evidence["album"] == {"sent": False, "batches": [], "captions": []}
        assert evidence.get("needs_decision")
        return

    cases = _ladder_cases()
    assert {ladder["effect"] for ladder in evidence["ladders"]} == {
        case["effects"][0] for case in _solo_probe_cases()
    }
    seen_cases: set[str] = set()
    total_runs = 0
    for ladder in evidence["ladders"]:
        effect = ladder["effect"]
        assert effect in _SLOTS
        assert ladder["family_id"]
        assert ladder["slot"] == _SLOTS[effect]
        assert ladder["ladder_parameter"] == _PARAMETERS[effect]
        assert ladder["review_clip"] == _REVIEW_CLIP
        assert ladder["status"] in {"passed", "failed", "rejected"}
        assert [value["label"] for value in ladder["values"]] == list(_LABELS)
        ladder_runs = ladder_successes = ladder_failures = 0
        for value in ladder["values"]:
            case_id = value["case_id"]
            assert case_id in cases, case_id
            assert case_id not in seen_cases, case_id
            assert case_id.endswith(f"-{value['label']}")
            seen_cases.add(case_id)
            case = cases[case_id]
            assert case.effects[0].name == effect
            assert value["effects"] == [effect]
            assert value["value"] == _parameter_value(case.effects[0].params, _PARAMETERS[effect])
            assert value["runs"] == value["successes"] + value["failures"]
            assert value["runs"] <= 1
            assert value["successes"] <= 1
            assert value["failures"] <= 1
            assert value["screen_check"] in {"passed", "rejected"}
            if value["screen_check"] == "rejected":
                assert value["reject_reason"]
            ladder_runs += value["runs"]
            ladder_successes += value["successes"]
            ladder_failures += value["failures"]
        assert ladder["runs"] == ladder_successes + ladder_failures
        assert ladder["runs"] == ladder_runs
        assert ladder["successes"] == ladder_successes
        assert ladder["failures"] == ladder_failures
        total_runs += ladder["runs"]
    assert seen_cases == set(cases)
    assert total_runs <= 24


def test_album_batches_match_visible_values_and_carry_the_verdict_format() -> None:
    """Album batches contain each visible ladder once with a complete caption."""
    evidence = _load(_EVIDENCE_JSON)
    if evidence["status"] == "no_candidates":
        return
    ladders = {ladder["effect"]: ladder for ladder in evidence["ladders"]}
    valid_effects = {effect for effect, ladder in ladders.items() if ladder["status"] == "passed"}
    rejected_effects = {
        effect for effect, ladder in ladders.items() if ladder["status"] == "rejected"
    }
    assert rejected_effects
    assert {"audio_replace", "curves"} <= rejected_effects
    assert rejected_effects == {entry["effect"] for entry in evidence["rejected_effects"]}
    for effect in rejected_effects:
        assert all(
            value["screen_check"] == "rejected" and value["reject_reason"]
            for value in ladders[effect]["values"]
        )
    album = evidence["album"]
    assert album["sent"] is True
    assert album["batches"]
    assert len(album["captions"]) == len(album["batches"])
    assert all(batch["sent"] is True for batch in album["batches"])
    assert {batch["effect"] for batch in album["batches"]} == valid_effects
    assert not {batch["effect"] for batch in album["batches"]} & rejected_effects

    seen: set[str] = set()
    sent_values = 0
    for batch in album["batches"]:
        effect = batch["effect"]
        ladder = ladders[effect]
        assert ladder["status"] == "passed"
        visible = {
            value["case_id"] for value in ladder["values"] if value["screen_check"] == "passed"
        }
        assert batch["case_ids"] == [
            value["case_id"] for value in ladder["values"] if value["screen_check"] == "passed"
        ]
        assert len(batch["case_ids"]) == 3
        assert set(batch["case_ids"]) <= visible
        assert not seen & set(batch["case_ids"])
        seen.update(batch["case_ids"])
        sent_values += len(batch["case_ids"])
        caption = batch["caption"]
        assert _VERDICT in caption
        assert effect in caption
        assert ladder["slot"] in caption
        assert ladder["review_clip"] in caption
        assert ladder["ladder_parameter"] in caption
        for case_id in batch["case_ids"]:
            assert case_id in caption
        assert caption in album["captions"]
    assert sent_values <= 24
    assert seen == {
        value["case_id"]
        for ladder in evidence["ladders"]
        for value in ladder["values"]
        if value["screen_check"] == "passed"
    }
    rejected = {entry["case_id"] for entry in evidence["rejected_effects"]}
    assert not seen & rejected
    for entry in evidence["rejected_effects"]:
        assert entry["effect"] in _SLOTS or entry["effect"] == "all"
        assert entry["reason"]


def test_evidence_has_no_control_spot_similarity_or_absolute_paths() -> None:
    """Evidence omits control, spot, metric and host-path tokens and stays compact."""
    text = _EVIDENCE_JSON.read_text(encoding="utf-8")
    markdown = _EVIDENCE_MD.read_text(encoding="utf-8")
    evidence = _load(_EVIDENCE_JSON)
    for token in _FORBIDDEN_TOKENS:
        assert token not in text.lower(), token
        assert token not in markdown.lower(), token
    assert _ABSOLUTE_PATH.search(text) is None
    assert _ABSOLUTE_PATH.search(markdown) is None
    assert _EVIDENCE_JSON.stat().st_size < 200 * 1024
    assert _EVIDENCE_MD.stat().st_size < 100 * 1024
    assert "control-max" not in text.lower()
    assert "control-max" not in markdown.lower()

    for node in _walk(evidence):
        if isinstance(node, dict):
            for key in node:
                assert key not in _FORBIDDEN_KEYS, key
        if isinstance(node, str):
            assert "control-max" not in node.lower()


def _check_no_candidates(evidence: dict[str, Any]) -> None:
    """Assert the no-candidate branch neither invents ladders nor sends albums."""
    assert evidence["status"] == "no_candidates"
    assert evidence["ladders"] == []
    assert evidence["rejected_effects"] == []
    assert evidence["album"] == {"sent": False, "batches": [], "captions": []}
    assert evidence["needs_decision"]


def test_no_candidates_branch_requires_needs_decision() -> None:
    """A no-candidate run records needs-decision without fake ladders or album."""
    evidence = {
        "status": "no_candidates",
        "ladders": [],
        "rejected_effects": [],
        "album": {"sent": False, "batches": [], "captions": []},
        "needs_decision": "no solo candidates in the probe",
    }
    _check_no_candidates(evidence)
    with pytest.raises(AssertionError):
        _check_no_candidates({**evidence, "ladders": [{"effect": "pad"}]})
    with pytest.raises(AssertionError):
        _check_no_candidates({**evidence, "album": {"sent": True, "batches": [], "captions": []}})


def _self_blur_cases() -> dict[str, Any]:
    return {case.id: case for case in load_cases(_SELF_BLUR)}


def _check_self_blur_probe(evidence: dict[str, Any]) -> None:
    """Assert the black-box tune probe has three distinct weak draws."""
    block = evidence["self_blur"]
    cases = _self_blur_cases()
    assert set(cases) == set(_SELF_BLUR_IDS)
    probe = block["probe"]
    assert probe["split"] == "tune"
    assert probe["judge_version"] == evidence["probe"]["judge_version"]
    assert probe["comparisons"] == 3
    assert probe["passed"] == 0
    assert probe["failed"] == 3
    assert probe["failure_codes"] == dict.fromkeys(_FAILURE_CODES, 3)
    assert [entry["case_id"] for entry in probe["cases"]] == list(_SELF_BLUR_IDS)
    assert len({entry["seed"] for entry in probe["cases"]}) == 3
    for entry in probe["cases"]:
        params = cases[entry["case_id"]].effects[0].params
        assert entry["passed"] is False
        assert set(entry["failure_codes"]) == _FAILURE_CODES
        assert params["pip_self_blur_zoom_min"] <= entry["zoom"] <= params["pip_self_blur_zoom_max"]
        assert (
            params["pip_self_blur_blur_sigma_min"]
            <= entry["blur_sigma"]
            <= params["pip_self_blur_blur_sigma_max"]
        )
        assert entry["scale"] == params["pip_self_blur_scale_min"] == 0.85


def _check_self_blur_album_and_size(evidence: dict[str, Any]) -> None:
    """Assert the sent album and strict size facts match the rendered values."""
    block = evidence["self_blur"]
    values = block["values"]
    assert [value["case_id"] for value in values] == list(_SELF_BLUR_IDS)
    assert [value["seed"] for value in values] == [
        entry["seed"] for entry in block["probe"]["cases"]
    ]
    assert all(value["label"] == "weak" and value["status"] == "failed" for value in values)
    assert len({value["seed"] for value in values}) == 3
    assert len({value["zoom"] for value in values}) == 3
    assert len({value["blur_sigma"] for value in values}) == 3
    for value, entry in zip(values, block["probe"]["cases"], strict=True):
        assert value["zoom"] == entry["zoom"]
        assert value["blur_sigma"] == entry["blur_sigma"]
        assert value["scale"] == entry["scale"] == 0.85
        assert value["failure_codes"] == entry["failure_codes"]
    album = block["album"]
    assert album["sent"] is True
    assert isinstance(album["message_id"], int) and album["message_id"] > 0
    assert album["case_ids"] == list(_SELF_BLUR_IDS)
    caption = album["caption"]
    assert _VERDICT in caption
    assert "pip_composite" in caption and "overlay" in caption
    assert _REVIEW_CLIP in caption and "ниже 0.85 запрещено" in caption
    for case_id in _SELF_BLUR_IDS:
        assert case_id in caption
    size = block["size"]
    assert size["S"] > 0
    assert size["M"] == DEFAULT_MAX_OUTPUT_BYTES
    assert size["L"] == min(size["M"], 2 * size["S"])
    assert len(size["actual"]) == 3 == len(size["ratios"])
    for actual, ratio in zip(size["actual"], size["ratios"], strict=True):
        assert actual < size["L"] and actual < size["M"] and actual < 2 * size["S"]
        assert ratio == pytest.approx(actual / size["S"], abs=0.001)
    assert size["source"] and size["cap_hit"] is False and size["status"] == "passed"


def _check_self_blur(evidence: dict[str, Any]) -> None:
    """Assert the additive self-blur block is complete and invents no verdict."""
    block = evidence["self_blur"]
    assert block["mode"] == "self_blur"
    assert block["effect"] == "pip_composite"
    assert block["slot"] == "overlay"
    assert block["review_clip"] == _REVIEW_CLIP
    assert block["frame_format"] == "1080x1920"
    assert block["case_file"] == "calibration/cases/v0.3.0/self-blur.json"
    _check_self_blur_probe(evidence)
    _check_self_blur_album_and_size(evidence)
    previous = block["previous_asset_album"]
    assert previous == {
        "message_id": 1938,
        "status": "invalid",
        "reason": "asset-based test grid; rejected in favor of self_blur",
        "shown": False,
        "album_repeated": False,
    }
    assert block["status"] == "awaiting_verdict"
    assert "verdict" not in block


def test_self_blur_cases_are_three_weak_copies_of_one_recipe() -> None:
    """The case file holds three weak solo draws with identical parameters."""
    cases = _self_blur_cases()
    assert tuple(cases) == _SELF_BLUR_IDS
    params = [dict(case.effects[0].params) for case in cases.values()]
    assert all(value == params[0] for value in params)
    assert params[0]["pip_composite_mode"] == "self_blur"
    assert params[0]["pip_self_blur_scale_min"] == params[0]["pip_self_blur_scale_max"] == 0.85
    assert params[0]["pip_self_blur_zoom_min"] == 1.1
    assert params[0]["pip_self_blur_zoom_max"] == 1.3
    assert params[0]["pip_self_blur_blur_sigma_min"] == 30.0
    assert params[0]["pip_self_blur_blur_sigma_max"] == 50.0
    assert params[0]["pip_require_asset"] is False
    text = _SELF_BLUR.read_text(encoding="utf-8")
    assert "/" not in text and ".mp4" not in text and "pip_dir" not in text
    profiles = {build_case_profile(case).id for case in cases.values()}
    assert len(profiles) == 3
    assert all(case.attempts == (0,) for case in cases.values())


def test_evidence_keeps_self_blur_additive_to_existing_blocks() -> None:
    """The self-blur block is complete without rewriting earlier evidence."""
    evidence = _load(_EVIDENCE_JSON)
    _check_self_blur(evidence)
    assert len(evidence["ladders"]) == 8
    assert len(evidence["album"]["batches"]) == 6
    assert {entry["effect"] for entry in evidence["rejected_effects"]} == {
        "audio_replace",
        "curves",
    }
    assert evidence["probe"]["totals"]["comparisons"] == 296


def test_self_blur_boundaries_fail_closed() -> None:
    """Missing values, duplicate seeds, oversize or invented verdicts are rejected."""
    base = _load(_EVIDENCE_JSON)
    _check_self_blur(base)
    mutations = (
        lambda value: value["self_blur"]["values"].pop(),
        lambda value: value["self_blur"]["values"][1].update(
            seed=value["self_blur"]["values"][0]["seed"]
        ),
        lambda value: value["self_blur"]["values"][0].update(scale=0.8),
        lambda value: value["self_blur"]["size"]["actual"].__setitem__(
            0, value["self_blur"]["size"]["L"]
        ),
        lambda value: value["self_blur"]["album"].update(sent=False),
        lambda value: value["self_blur"].update(verdict="ок"),
        lambda value: value["self_blur"]["previous_asset_album"].update(status="accepted"),
        lambda value: value["self_blur"].update(status="verdict_received"),
        lambda value: value["self_blur"]["album"].update(caption="без формата"),
    )
    for mutate in mutations:
        broken = copy.deepcopy(base)
        mutate(broken)
        with pytest.raises(AssertionError):
            _check_self_blur(broken)


def test_size_blocks_record_policy_rejection_and_checks() -> None:
    """Top-level size blocks match the approval and keep strict size facts."""
    evidence = _load(_EVIDENCE_JSON)
    approval_path = _ROOT / "calibration" / "approvals" / "v0.3.0.json"
    approval = json.loads(approval_path.read_text(encoding="utf-8"))
    summary = _load(_REPORTS / "summary.json")
    visual = approval["visual_approval"]
    assert evidence["size_policy"] == visual["size_policy"] == summary["size_policy"]
    assert evidence["size_rejections"] == visual["size_rejections"]
    assert evidence["size_rejections"] == summary["size_rejections"]
    policy = evidence["size_policy"]
    assert policy["limit_formula"] == "min(max_output_bytes, 2 * source_size_bytes)"
    assert policy["max_output_bytes"] == DEFAULT_MAX_OUTPUT_BYTES
    assert policy["limit_bytes"] == min(policy["max_output_bytes"], 2 * policy["source_size_bytes"])
    rejection = evidence["size_rejections"][0]
    assert rejection["effect"] == "brightness_flicker"
    assert rejection["status"] == "rejected_by_size"
    assert rejection["files_deleted"] is True and rejection["shown"] is False
    assert all(size >= policy["limit_bytes"] for size in rejection["actual_sizes_bytes"].values())
    checks = {check["effect"]: check for check in evidence["size_checks"]}
    assert set(checks) == {"rotate", "rotation_wobble", "pip_composite"}
    for check in checks.values():
        assert check["cap_hit"] is False and check["status"] == "passed"
        assert all(size < check["limit_bytes"] for size in check["actual_sizes_bytes"].values())
    assert [check["effect"] for check in visual["size_checks"]] == list(checks)
    text = _EVIDENCE_JSON.read_text(encoding="utf-8") + _EVIDENCE_MD.read_text(encoding="utf-8")
    assert "rejected_by_size" in text and "7564710" in text
