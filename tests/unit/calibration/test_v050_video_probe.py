"""Committed v0.5.0 blind video probe case and report invariants."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.5.0" / "probe-video.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.5.0"
_ALLOWED_CODES = {"video_fingerprint_match", "audio_fingerprint_match"}


def _words(raw: str) -> list[str]:
    return raw.split()  # noqa: SIM905 - keep recipe order readable


_TUNE_VIDEOS = tuple(
    _words(
        "voice/53_02_04 voice/53_02_05 voice/53_02_06 music/009 "
        "music/010 music/011 music/022 music/023"
    )
)


_SOLO = set(
    _words(
        "probe-video-dct-perturb probe-video-pixel-perturb probe-video-frame-blend "
        "probe-video-frame-ghosting probe-video-micro-cuts probe-video-time-trim "
        "probe-video-gate-weave probe-video-camera-jitter probe-video-zoom-breathing "
        "probe-video-ghost-composite probe-video-particles probe-video-edge-detect "
        "probe-video-unsharp probe-video-brightness probe-video-saturation "
        "probe-video-gamma-rgb probe-video-hue-saturation probe-video-curves "
        "probe-video-colorbalance-shadows probe-video-colorbalance-midtones"
    )
)
_CASCADES = {
    "probe-video-cascade-dct-pixel-ghost": _words(
        "dct_perturb pixel_perturb ghost_composite frame_ghosting"
    ),
    "probe-video-cascade-temporal": _words("micro_cuts pixel_perturb ghost_composite unsharp"),
    "probe-video-cascade-particles-edge": _words("particles edge_detect unsharp pixel_perturb"),
    "probe-video-cascade-color": _words(
        "brightness saturation gamma_rgb hue_saturation curves "
        "colorbalance_shadows colorbalance_midtones"
    ),
    "probe-video-cascade-jitter-gate": _words(
        "camera_jitter zoom_breathing gate_weave ghost_composite"
    ),
    "probe-video-cascade-dct-particles-color": _words(
        "dct_perturb particles ghost_composite curves colorbalance_midtones unsharp"
    ),
    "probe-video-cascade-all-with-approved": _words(
        "dct_perturb pixel_perturb ghost_composite particles frame_blend "
        "frame_ghosting gate_weave camera_jitter zoom_breathing edge_detect "
        "unsharp curves rotate rotation_wobble pip_composite"
    ),
    "probe-video-cascade-approved-rotate-selfblur": _words(
        "dct_perturb rotate rotation_wobble pip_composite pixel_perturb "
        "frame_blend ghost_composite unsharp"
    ),
    "probe-video-cascade-approved-temporal": _words(
        "time_trim rotate rotation_wobble pip_composite frame_blend "
        "frame_ghosting gate_weave camera_jitter zoom_breathing"
    ),
    "probe-video-cascade-approved-color": _words(
        "rotate rotation_wobble pip_composite edge_detect brightness saturation "
        "hue_saturation curves colorbalance_shadows colorbalance_midtones unsharp"
    ),
}
_PRE_PASSES = {"dct_perturb", "micro_cuts", "audio_replace"}
_DURATION_CHANGERS = {"micro_cuts", "segment_speed", "speed", "frame_repeat"}
_FORBIDDEN_EFFECTS = {
    "audio_replace",
    "audio_noise",
    "pad",
    "aspect_ratio_fill",
    "brightness_flicker",
    "lut3d",
    "noise_main",
    "noise_dust",
    "dilate",
    "erode",
    "crop",
    "vignette",
    "random_zoom_jumps",
}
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


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_document() -> dict[str, Any]:
    return _load(_CASES)


def _names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def _params(case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {effect["name"]: effect["params"] for effect in case["effects"]}


def test_cases_load_and_cover_the_video_probe() -> None:
    """Thirty unique recipes cover 20 solo effects and 10 cascades."""
    document = _case_document()
    assert len(document["cases"]) == 30
    cases = load_cases(_CASES)
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids)) == 30
    assert all(case.attempts == (0,) for case in cases)
    assert all(case.effects for case in cases)
    assert set(ids) == _SOLO | set(_CASCADES)
    by_id = {case["id"]: case for case in document["cases"]}
    for case_id in _SOLO:
        assert len(_names(by_id[case_id])) == 1
    for case_id, expected in _CASCADES.items():
        assert _names(by_id[case_id]) == expected
    covered = {effect.name for case in cases for effect in case.effects}
    solo_effects = {case_id.removeprefix("probe-video-").replace("-", "_") for case_id in _SOLO}
    assert len(solo_effects) == 20 and solo_effects <= covered
    assert covered & _FORBIDDEN_EFFECTS == set()
    assert all(len(set(_names(c))) == len(_names(c)) for c in document["cases"])


def test_pre_pass_and_duration_order_match_the_engine() -> None:
    """At most one pre-pass, first, and no trim after a micro-cut pre-pass."""
    for case in _case_document()["cases"]:
        names = _names(case)
        declared = [name for name in names if name in _PRE_PASSES]
        assert len(declared) <= 1, case["id"]
        if declared:
            assert names.index(declared[0]) == 0, case["id"]
        assert not {"dct_perturb", "micro_cuts"} <= set(names), case["id"]
        if "micro_cuts" in names:
            cut_index = names.index("micro_cuts")
            assert "time_trim" not in names[cut_index + 1 :], case["id"]
            assert "segment_speed" not in names[cut_index + 1 :], case["id"]
        if "time_trim" in names:
            trim_index = names.index("time_trim")
            for changer in _DURATION_CHANGERS:
                if changer in names:
                    assert trim_index < names.index(changer), case["id"]


def test_case_params_force_application_and_approved_bounds() -> None:
    """Every schema switch is explicit and approved cascades stay bounded."""
    by_id = {case["id"]: case for case in _case_document()["cases"]}
    for case in by_id.values():
        for effect in case["effects"]:
            params = effect["params"]
            for key, value in params.items():
                if key.endswith("_probability_min"):
                    assert value == 1.0, (case["id"], key)
                    assert params[key[:-4] + "_max"] == 1.0, (case["id"], key)
                if key.endswith("_channel_skip_min") or key.endswith("_skip_min"):
                    assert value == 0.0, (case["id"], key)
                if key.endswith("_enabled"):
                    assert value is True, (case["id"], key)
            name = effect["name"]
            if name == "curves":
                assert params["curves_probability_min"] == 1.0
            if name == "dct_perturb":
                assert params["dct_perturb_channel_skip_min"] == 0.0
                assert params["dct_perturb_strength_min"] > 0.0
            if name == "time_trim":
                assert params["time_trim_start_seconds_min"] == 0.5
                assert params["time_trim_end_seconds_min"] == 0.5
    for case_id in _CASCADES:
        names = _names(by_id[case_id])
        params = _params(by_id[case_id])
        if "rotate" in names:
            assert 0.0 < params["rotate"]["rotate_max"] <= 4.0, case_id
        if "rotation_wobble" in names:
            assert 0.0 < params["rotation_wobble"]["rotation_wobble_depth_max"] <= 2.0
        if "pip_composite" in names:
            pip = params["pip_composite"]
            assert pip["pip_composite_mode"] == "self_blur"
            assert pip["pip_require_asset"] is False
            assert pip["pip_self_blur_scale_min"] == 0.85
            assert 1.10 <= pip["pip_self_blur_zoom_min"] <= pip["pip_self_blur_zoom_max"] <= 1.30
            assert 30.0 <= pip["pip_self_blur_blur_sigma_min"] <= 50.0
            assert pip["pip_self_blur_blur_sigma_max"] <= 50.0


def test_report_cases_match_the_case_file() -> None:
    """Every case keeps its recipe, eight tune videos and consistent counters."""
    report = _load(_REPORTS / "probe-video.json")
    assert report["version"] == "v0.5.0"
    assert report["case_file"] == "calibration/cases/v0.5.0/probe-video.json"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["copies"] == 1
    assert report["counts"] == {"cases": 30, "videos": 8, "comparisons": 240}
    assert isinstance(report["judge_version"], str) and report["judge_version"]
    cases = {case["id"]: case for case in _case_document()["cases"]}
    rows = {case["case_id"]: case for case in report["cases"]}
    assert set(rows) == set(cases)
    for case_id, case in cases.items():
        row = rows[case_id]
        assert row["kind"] == ("solo" if case_id in _SOLO else "cascade")
        assert row["effects"] == _names(case)
        assert row["params"] == _params(case)
        matrix = row["matrix"]
        assert row["comparisons"] == len(matrix) == 8
        assert {entry["video_id"] for entry in matrix} == set(_TUNE_VIDEOS)
        assert row["passed"] + row["failed"] + row["skipped"] == row["comparisons"]
        assert row["video_candidate"] == (row["video_broken"] > 0)
        assert row["both_candidate"] == (row["both_broken"] > 0)


def test_report_matrix_rules_and_totals_add_up() -> None:
    """Broken fingerprint counters follow the committed candidate rule."""
    report = _load(_REPORTS / "probe-video.json")
    totals = report["totals"]
    codes_total: Counter[str] = Counter()
    for row in report["cases"]:
        video_broken = audio_broken = both_broken = 0
        observed: Counter[str] = Counter()
        for entry in row["matrix"]:
            assert entry["category"] == entry["video_id"].split("/", 1)[0]
            assert entry["status"] in {"passed", "failed", "skipped"}
            assert set(entry["failure_codes"]) <= _ALLOWED_CODES
            observed.update(entry["failure_codes"])
            if entry["status"] == "skipped":
                continue
            missing_video = "video_fingerprint_match" not in entry["failure_codes"]
            missing_audio = "audio_fingerprint_match" not in entry["failure_codes"]
            video_broken += int(missing_video)
            audio_broken += int(missing_audio)
            both_broken += int(missing_video and missing_audio)
        assert row["video_fingerprint_count"] == observed["video_fingerprint_match"]
        assert row["audio_fingerprint_count"] == observed["audio_fingerprint_match"]
        assert row["video_broken"] == video_broken
        assert row["audio_broken"] == audio_broken
        assert row["both_broken"] == both_broken
        assert row["passed"] == sum(1 for e in row["matrix"] if e["status"] == "passed")
        assert row["failed"] == sum(1 for e in row["matrix"] if e["status"] == "failed")
        codes_total.update(observed)
    assert totals["comparisons"] == sum(row["comparisons"] for row in report["cases"]) == 240
    assert totals["passed"] == sum(row["passed"] for row in report["cases"])
    assert totals["failed"] == sum(row["failed"] for row in report["cases"])
    assert totals["skipped"] == sum(row["skipped"] for row in report["cases"])
    assert totals["comparisons"] == totals["passed"] + totals["failed"] + totals["skipped"]
    expected_codes = {code: codes_total.get(code, 0) for code in _ALLOWED_CODES}
    assert totals["failure_codes"] == expected_codes
    assert report["aggregates"]["failure_codes"] == expected_codes
    assert totals["video_candidates"] == sum(1 for row in report["cases"] if row["video_candidate"])
    assert totals["both_candidates"] == sum(1 for row in report["cases"] if row["both_candidate"])


def test_report_rejections_external_and_rerun_contract() -> None:
    """Auto-rejections leave skips, and reruns use placeholders only."""
    report = _load(_REPORTS / "probe-video.json")
    assert isinstance(report["rejections"], list)
    rejected = {(item["case_id"], item["video_id"]) for item in report["rejections"]}
    for row in report["cases"]:
        for entry in row["matrix"]:
            if entry["status"] == "skipped":
                assert (row["case_id"], entry["video_id"]) in rejected
    external = report["external"]
    for key, value in external.items():
        if key != "content_id_judge_version":
            assert isinstance(value, str) and value.startswith("$"), key
    commands = report["rerun_commands"]
    assert len(commands) == 2
    assert all("$" in command and "--split tune" in command for command in commands)
    assert "calibration sweep" in commands[0] and "--no-contact-sheets" in commands[0]
    assert "calibration baseline" in commands[1] and "--renders-dir" in commands[1]


def test_committed_artifacts_have_no_scores_paths_or_media() -> None:
    """Case and report files stay compact and free of forbidden tokens."""
    assert (_REPORTS / "probe-video.json").stat().st_size < 200 * 1024
    assert (_REPORTS / "probe-video.md").stat().st_size < 100 * 1024
    for path in (_CASES, _REPORTS / "probe-video.json", _REPORTS / "probe-video.md"):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"
