"""Committed v0.5.0 video album case and report invariants."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.5.0" / "video-album.json"
_PROBE_CASES = _ROOT / "calibration" / "cases" / "v0.5.0" / "probe-video.json"
_PROBE_REPORT = _ROOT / "calibration" / "reports" / "v0.5.0" / "probe-video.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.5.0"

_SOURCE_BYTES = 3_782_355
_MAX_BYTES = 50_000_000
_LIMIT_BYTES = 7_564_710
_REVIEW_CLIP = "voice/53_02_04"
_STATUSES = {"ready", "awaiting_verdict", "verdict_received", "no_candidates"}
_FORBIDDEN_TOKENS = (
    "score",
    "threshold",
    "similarity",
    "ssim",
    "psnr",
    "vmaf",
    "face_preservation",
    "face_crop",
    "/home/",
    "/tmp/",
    ".mp4",
    "base64",
)
_REQUIRED_QC = ("black_frames", "freeze", "flicker", "crop", "uniform_frames", "audio_level")


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _probe_cases() -> dict[str, dict[str, Any]]:
    return {case["id"]: case for case in _load(_PROBE_CASES)["cases"]}


def _album_cases() -> dict[str, dict[str, Any]]:
    return {case["id"]: case for case in _load(_CASES)["cases"]}


def _names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def _params(case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {effect["name"]: effect["params"] for effect in case["effects"]}


def _expected_selection() -> list[str]:
    candidates = [case for case in _load(_PROBE_REPORT)["cases"] if case["video_candidate"]]
    ordered = sorted(
        candidates,
        key=lambda case: (-case["video_broken"], -case["both_broken"], case["case_id"]),
    )
    return [case["case_id"] for case in ordered[:3]]


def test_cases_select_only_probe_candidates_in_rank_order() -> None:
    """The album keeps the top three probe candidates and their exact recipes."""
    document = _load(_CASES)
    cases = load_cases(_CASES)
    ids = [case.id for case in cases]
    expected = _expected_selection()
    assert expected
    assert ids == expected
    assert len(ids) == len(set(ids)) <= 3
    assert all(case.attempts == (0,) for case in cases)
    assert all(case.effects for case in cases)
    probe_report = _load(_PROBE_REPORT)
    candidate_ids = {case["case_id"] for case in probe_report["cases"] if case["video_candidate"]}
    assert set(ids) <= candidate_ids
    probe = _probe_cases()
    for case_id, album_case in _album_cases().items():
        assert album_case["effects"] == probe[case_id]["effects"], case_id
        assert len(set(_names(album_case))) == len(_names(album_case)), case_id
    assert document["cases"] == [probe[case_id] for case_id in expected]


def test_case_bounds_pre_pass_and_no_assets() -> None:
    """Recipes keep approved visual bounds, pre-pass order and no asset paths."""
    for case_id, case in _album_cases().items():
        names = _names(case)
        params = _params(case)
        pre_passes = [name for name in names if name in {"dct_perturb", "micro_cuts"}]
        assert len(pre_passes) <= 1, case_id
        if pre_passes:
            assert names.index(pre_passes[0]) == 0, case_id
        assert not {"dct_perturb", "micro_cuts"} <= set(names), case_id
        if "rotate" in names:
            rotate = params["rotate"]
            assert 0.0 < rotate["rotate_min"] <= rotate["rotate_max"] <= 4.0, case_id
        if "rotation_wobble" in names:
            wobble = params["rotation_wobble"]
            assert 0.0 < wobble["rotation_wobble_depth_max"] <= 2.0, case_id
        if "pip_composite" in names:
            pip = params["pip_composite"]
            assert pip["pip_composite_mode"] == "self_blur", case_id
            assert pip["pip_require_asset"] is False, case_id
            assert pip["pip_skip_min"] == pip["pip_skip_max"] == 0.0, case_id
            assert pip["pip_self_blur_scale_min"] == pip["pip_self_blur_scale_max"] == 0.85
            assert 1.10 <= pip["pip_self_blur_zoom_min"] <= pip["pip_self_blur_zoom_max"] <= 1.30
            assert pip["pip_self_blur_blur_sigma_min"] >= 30.0, case_id
            assert pip["pip_self_blur_blur_sigma_max"] <= 50.0, case_id
        for effect in case["effects"]:
            for key, value in effect["params"].items():
                if key.endswith("_enabled"):
                    assert value is True, (case_id, key)
                if key.endswith("_probability_min"):
                    assert value == 1.0, (case_id, key)
                if key.endswith("_skip_min") or key.endswith("_channel_skip_min"):
                    assert value == 0.0, (case_id, key)
    text = _CASES.read_text(encoding="utf-8").lower()
    for token in ("/home/", "/tmp/", "base64", ".mp4"):
        assert token not in text


def test_report_selection_sweep_and_size_gate() -> None:
    """Report selection and size facts match the probe and the strict size gate."""
    report = _load(_REPORTS / "video-album.json")
    expected = _expected_selection()
    assert report["version"] == "v0.5.0"
    assert report["work_order"] == "video-album"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["review_clip"] == _REVIEW_CLIP
    assert report["source_probe"] == "calibration/reports/v0.5.0/probe-video.json"
    assert report["selection"]["selected"] == expected
    assert report["selection"]["considered"] >= len(expected)
    sweep = report["sweep"]
    assert sweep["ok"] is True
    assert sweep["runs"] == sweep["successes"] == len(expected)
    assert sweep["failures"] == 0
    assert sweep["video_filter"] == _REVIEW_CLIP
    assert sweep["contact_sheets"] == 0
    assert [case["case_id"] for case in report["candidates"]] == expected
    for candidate in report["candidates"]:
        size = candidate["size"]
        assert size["source_bytes"] == _SOURCE_BYTES
        assert size["max_output_bytes"] == _MAX_BYTES
        assert size["limit_bytes"] == min(_MAX_BYTES, 2 * _SOURCE_BYTES) == _LIMIT_BYTES
        actual = size["actual_bytes"]
        assert isinstance(actual, int) and actual > 0
        assert actual < size["limit_bytes"] and actual < size["max_output_bytes"]
        assert size["status"] == "passed"
        assert size["ratio_to_source"] == round(actual / _SOURCE_BYTES, 6)
        assert size["ratio_to_limit"] == round(actual / _LIMIT_BYTES, 6)
        assert size["cap_hit"] is (actual * 100 >= 95 * _LIMIT_BYTES)
        assert candidate["shown"] is True
        assert "rejected_reason" not in candidate


def test_report_format_and_integrity_facts() -> None:
    """Every shown render keeps 1080x1920, audio and integrity checks."""
    report = _load(_REPORTS / "video-album.json")
    for candidate in report["candidates"]:
        check = candidate["format_check"]
        assert check["frame_format"] == "1080x1920"
        assert (check["width"], check["height"]) == (1080, 1920)
        assert check["aspect"] == "9:16"
        assert check["fps"] == 24.0
        assert check["duration_s"] > 0
        assert check["audio_stream"] is True
        assert check["qc_integrity"] == "passed"
        assert set(_REQUIRED_QC) <= set(check["qc_checks"])
        assert all(value == "pass" for value in check["qc_checks"].values())


def test_album_and_verdicts_are_not_invented() -> None:
    """Album batches match sent files, and pending verdicts stay empty."""
    report = _load(_REPORTS / "video-album.json")
    album = report["album"]
    assert report["status"] in _STATUSES
    assert album["sent"] is True
    ids = album["message_ids"]
    assert len(ids) == len(set(ids)) == len(report["candidates"])
    assert album["message_id"] == ids[0]
    assert all(isinstance(message_id, int) and message_id > 0 for message_id in ids)
    assert len(album["captions"]) == len(album["files"]) == len(album["batches"]) == len(ids)
    assert all(path.startswith("$") and ".mp4" not in path for path in album["files"])
    for candidate, message_id, caption in zip(
        report["candidates"], ids, album["captions"], strict=True
    ):
        assert candidate["album_message_id"] == message_id
        assert candidate["case_id"] in caption
        assert _REVIEW_CLIP in caption
        assert "ок / перебор / херня" in caption
        assert "верхний предел" in caption
        assert "слоты" in caption
        assert "rotate" in caption and "wobble" in caption
        assert "self" in caption and "blur" in caption
    if report["status"] == "awaiting_verdict":
        assert report["verdicts"] == []
    for verdict in report["verdicts"]:
        assert verdict["case_id"] in report["selection"]["selected"]
        assert verdict["shown_before_reject"] is True
        assert verdict["quote"]
        assert verdict["album_message_id"] in ids
        if verdict["verdict"] == "ок":
            assert verdict["accepted"] is True
            assert verdict["upper_bound"]
        else:
            assert verdict["rejected"] is True
    shown = {candidate["case_id"] for candidate in report["candidates"] if candidate["shown"]}
    rejected_auto = {
        candidate["case_id"]
        for candidate in report["candidates"]
        if not candidate["shown"] and "rejected_reason" in candidate
    }
    assert not rejected_auto & shown


def test_external_commands_and_artifacts_are_compact() -> None:
    """Placeholders only, no media paths and size limits for committed files."""
    report = _load(_REPORTS / "video-album.json")
    for value in report["external"].values():
        assert isinstance(value, str) and value.startswith("$")
    assert len(report["rerun_commands"]) == 1
    command = report["rerun_commands"][0]
    assert "$OUT_ALBUM" in command and "$CORPUS_DIR" in command
    assert "--video-id voice/53_02_04" in command
    assert "--no-contact-sheets" in command
    assert (_REPORTS / "video-album.json").stat().st_size < 200 * 1024
    assert (_REPORTS / "video-album.md").stat().st_size < 100 * 1024
    paths = (_CASES, _REPORTS / "video-album.json", _REPORTS / "video-album.md")
    for path in paths:
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"
