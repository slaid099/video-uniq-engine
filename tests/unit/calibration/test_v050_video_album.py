"""Committed v0.5.0 video album case, report and verdict invariants."""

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
_NEW_MESSAGE_IDS = {"video-album-cascade-all-no-edge": 1951, "video-album-brightness-1-18": 1952}
_ALL_MESSAGE_IDS = [1948, 1949, 1950, 1951, 1952]
_BRIGHTNESS_QUOTE = "первая пересвет, я бы слабее делал на видео пересвет"
_EDGE_QUOTE = (
    "просто чёрный фон, и как будто карандашом белым нарисована девушка... Это невозможно смотреть"
)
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


def _expected_initial() -> list[str]:
    candidates = [case for case in _load(_PROBE_REPORT)["cases"] if case["video_candidate"]]
    ordered = sorted(
        candidates,
        key=lambda case: (-case["video_broken"], -case["both_broken"], case["case_id"]),
    )
    return [case["case_id"] for case in ordered[:3]]


def test_followup_selection_and_rounds() -> None:
    """Round 1 keeps the probe ranking; round 2 follows the verdict request."""
    report = _load(_REPORTS / "video-album.json")
    selection = report["selection"]
    assert report["version"] == "v0.5.0"
    assert report["work_order"] == "video-album"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["review_clip"] == _REVIEW_CLIP
    assert report["source_probe"] == "calibration/reports/v0.5.0/probe-video.json"
    assert selection["initial"] == _expected_initial()
    assert selection["selected"] == list(_album_cases()) == list(_NEW_MESSAGE_IDS)
    assert selection["followup"]["verdict_message_ids"] == [1948, 1949, 1950]
    assert selection["followup"]["brightness_upper_bound"] == 1.18
    assert selection["followup"]["excluded_effects"] == ["edge_detect"]
    assert selection["followup"]["removed_candidates"] == [
        "probe-video-edge-detect",
        "probe-video-cascade-particles-edge",
        "probe-video-cascade-all-with-approved",
        "probe-video-cascade-approved-color",
    ]
    assert selection["followup"]["request"]
    assert [candidate["round"] for candidate in report["candidates"]] == [1, 1, 1, 2, 2]
    assert report["candidates"][3]["case_id"] == "video-album-cascade-all-no-edge"
    assert report["candidates"][4]["case_id"] == "video-album-brightness-1-18"


def test_cases_derive_from_probe_with_bounds_and_no_edge() -> None:
    """The cascade drops edge_detect, brightness 1.18 stays at the new cap."""
    document = _load(_CASES)
    cases = load_cases(_CASES)
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids)) == 2
    assert all(case.attempts == (0,) for case in cases)
    probe = _probe_cases()
    cascade = _album_cases()["video-album-cascade-all-no-edge"]
    expected_effects = [
        effect
        for effect in probe["probe-video-cascade-all-with-approved"]["effects"]
        if effect["name"] != "edge_detect"
    ]
    assert cascade["effects"] == expected_effects
    assert "edge_detect" not in _names(cascade)
    names = _names(cascade)
    assert names[0] == "dct_perturb"
    assert "micro_cuts" not in names
    assert len(set(names)) == len(names)
    params = _params(cascade)
    assert 0.0 < params["rotate"]["rotate_max"] <= 4.0
    assert 0.0 < params["rotation_wobble"]["rotation_wobble_depth_max"] <= 2.0
    pip = params["pip_composite"]
    assert pip["pip_composite_mode"] == "self_blur"
    assert pip["pip_require_asset"] is False
    assert pip["pip_skip_min"] == pip["pip_skip_max"] == 0.0
    assert pip["pip_self_blur_scale_min"] == pip["pip_self_blur_scale_max"] == 0.85
    assert 1.10 <= pip["pip_self_blur_zoom_min"] <= pip["pip_self_blur_zoom_max"] <= 1.30
    assert pip["pip_self_blur_blur_sigma_min"] >= 30.0
    assert pip["pip_self_blur_blur_sigma_max"] <= 50.0
    brightness = _album_cases()["video-album-brightness-1-18"]
    assert brightness["effects"] == [
        {
            "name": "brightness",
            "params": {"brightness_min": 1.18, "brightness_max": 1.18},
        }
    ]
    assert 0.0 <= brightness["effects"][0]["params"]["brightness_max"] <= 1.18
    for case in document["cases"]:
        for effect in case["effects"]:
            for key, value in effect["params"].items():
                if key.endswith("_enabled"):
                    assert value is True, (case["id"], key)
                if key.endswith("_probability_min"):
                    assert value == 1.0, (case["id"], key)
                if key.endswith("_skip_min") or key.endswith("_channel_skip_min"):
                    assert value == 0.0, (case["id"], key)
    text = _CASES.read_text(encoding="utf-8").lower()
    for token in ("edge_detect", "/home/", "/tmp/", "base64", ".mp4"):
        assert token not in text


def test_new_candidates_format_size_and_qc() -> None:
    """Both new renders keep 1080x1920, integrity QC and strict size."""
    report = _load(_REPORTS / "video-album.json")
    cases = _album_cases()
    new = [candidate for candidate in report["candidates"] if candidate["round"] == 2]
    assert [candidate["case_id"] for candidate in new] == list(cases)
    assert report["sweep"]["ok"] is True
    assert report["sweep"]["runs"] == report["sweep"]["successes"] == 2
    assert report["sweep"]["failures"] == 0
    assert report["sweep"]["video_filter"] == _REVIEW_CLIP
    assert report["sweep"]["contact_sheets"] == 0
    for candidate in new:
        case = cases[candidate["case_id"]]
        assert candidate["effects"] == _names(case)
        assert candidate["params"] == _params(case)
        assert candidate["album_message_id"] == _NEW_MESSAGE_IDS[candidate["case_id"]]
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
        size = candidate["size"]
        assert size["source_bytes"] == _SOURCE_BYTES
        assert size["max_output_bytes"] == _MAX_BYTES
        assert size["limit_bytes"] == min(_MAX_BYTES, 2 * _SOURCE_BYTES) == _LIMIT_BYTES
        actual = size["actual_bytes"]
        assert actual < size["limit_bytes"] and actual < size["max_output_bytes"]
        assert size["status"] == "passed"
        assert size["ratio_to_source"] == round(actual / _SOURCE_BYTES, 6)
        assert size["ratio_to_limit"] == round(actual / _LIMIT_BYTES, 6)
        assert size["cap_hit"] is (actual * 100 >= 95 * _LIMIT_BYTES)
        assert candidate["shown"] is True
        assert "rejected_reason" not in candidate


def test_verdicts_are_verbatim_and_cover_the_album() -> None:
    """All five shown candidates carry verbatim verdicts; round 2 is approved."""
    report = _load(_REPORTS / "video-album.json")
    verdicts = {verdict["case_id"]: verdict for verdict in report["verdicts"]}
    expected_ids = set(report["selection"]["initial"]) | set(report["selection"]["selected"])
    assert set(verdicts) == expected_ids
    brightness = verdicts["probe-video-brightness"]
    assert brightness["verdict"] == "перебор"
    assert brightness["quote"] == _BRIGHTNESS_QUOTE
    assert brightness["date"] == "2026-12-29"
    assert brightness["album_message_id"] == 1948
    assert brightness["interpretation"].startswith("upper_bound_lowered")
    assert brightness["accepted"] is False and brightness["rejected"] is True
    assert brightness["upper_bound"]["max"] == 1.18
    assert brightness["effect_rejected"] is False
    for case_id in (
        "probe-video-cascade-all-with-approved",
        "probe-video-cascade-approved-color",
    ):
        rejected = verdicts[case_id]
        assert rejected["verdict"] == "херня"
        assert rejected["quote"] == _EDGE_QUOTE
        assert rejected["date"] == "2026-12-29"
        assert rejected["accepted"] is False and rejected["rejected"] is True
        assert rejected["effect_rejected"] is True
        assert rejected["rejected_effect"] == "edge_detect"
    assert verdicts["probe-video-cascade-all-with-approved"]["album_message_id"] == 1949
    assert verdicts["probe-video-cascade-approved-color"]["album_message_id"] == 1950
    cases = _album_cases()
    cascade = verdicts["video-album-cascade-all-no-edge"]
    assert cascade["verdict"] == "ок"
    assert cascade["quote"] == "Одобряю."
    assert cascade["date"] == "2026-12-29"
    assert cascade["album_message_id"] == 1951
    assert cascade["interpretation"].startswith("accepted")
    assert cascade["accepted"] is True and cascade["rejected"] is False
    assert cascade["effect_rejected"] is False
    bound = cascade["upper_bound"]
    assert bound["effects"] == _names(cases["video-album-cascade-all-no-edge"])
    assert bound["params"] == _params(cases["video-album-cascade-all-no-edge"])
    assert bound["brightness_max"] == 1.18
    assert bound["rejected_effects"] == ["edge_detect"]
    approved = verdicts["video-album-brightness-1-18"]
    assert approved["verdict"] == "ок"
    assert approved["quote"] == "Одобряю."
    assert approved["date"] == "2026-12-29"
    assert approved["album_message_id"] == 1952
    assert approved["accepted"] is True and approved["rejected"] is False
    assert approved["upper_bound"] == {"effect": "brightness", "max": 1.18, "engine_min": 0.0}
    assert all(verdict["shown_before_reject"] is True for verdict in verdicts.values())
    assert report["rejected_effects"] == ["edge_detect"]
    assert report["status"] == "verdict_received"
    assert report["status"] in _STATUSES
    for candidate in report["candidates"]:
        if "edge_detect" in candidate["effects"]:
            assert verdicts[candidate["case_id"]]["effect_rejected"] is True
        if candidate["round"] == 2:
            assert verdicts[candidate["case_id"]]["accepted"] is True


def test_album_batches_and_captions_match_sent_messages() -> None:
    """Current album and its history match the five sent batches and captions."""
    report = _load(_REPORTS / "video-album.json")
    album = report["album"]
    assert album["sent"] is True
    assert album["message_ids"] == [1951, 1952]
    assert album["message_id"] == 1951
    assert album["previous"]["message_ids"] == [1948, 1949, 1950]
    assert album["previous"]["message_id"] == 1948
    assert len(album["captions"]) == len(album["files"]) == len(album["batches"]) == 2
    assert len(album["previous"]["captions"]) == 3
    assert [batch["message_id"] for batch in album["batches"]] == [1951, 1952]
    assert [batch["message_id"] for batch in album["previous"]["batches"]] == [1948, 1949, 1950]
    assert sorted(album["message_ids"] + album["previous"]["message_ids"]) == _ALL_MESSAGE_IDS
    assert album["all_message_ids"] == _ALL_MESSAGE_IDS
    files = album["files"] + album["previous"]["files"]
    assert all(path.startswith("$") and ".mp4" not in path for path in files)
    candidates = {candidate["case_id"]: candidate for candidate in report["candidates"]}
    for batch in album["batches"] + album["previous"]["batches"]:
        assert candidates[batch["case_id"]]["album_message_id"] == batch["message_id"]
    captions = album["previous"]["captions"] + album["captions"]
    for caption, candidate in zip(captions, report["candidates"], strict=True):
        assert candidate["case_id"] in caption
        assert _REVIEW_CLIP in caption
        assert "ок / перебор / херня" in caption
        assert "верхний предел" in caption
        assert "слоты" in caption
        assert "rotate" in caption and "wobble" in caption
        assert "self" in caption and "blur" in caption
    cascade_caption = album["captions"][0]
    assert "edge_detect" in cascade_caption and "1.18" not in cascade_caption
    brightness_caption = album["captions"][1]
    assert "brightness=1.18" in brightness_caption and "edge_detect" not in brightness_caption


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
