"""Committed v0.3.0 blind probe case and matrix invariants."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.3.0"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.3.0"
_ALLOWED_CODES = {"video_fingerprint_match", "audio_fingerprint_match"}
_TUNE_VIDEOS = (
    "voice/53_02_04",
    "voice/53_02_05",
    "voice/53_02_06",
    "music/022",
    "music/023",
    "music/009",
    "music/010",
    "music/011",
)
_FORBIDDEN_TOKENS = (
    "ssim",
    "psnr",
    "vmaf",
    "face_preservation",
    "face_crop",
    "vmaf_skipped",
    "vmaf_skip_reasons",
    "qc_skips",
    "score",
    "threshold",
    "/home/",
    ".mp4",
    "base64",
    "/tmp/",
)
_SOLO_EFFECTS = {
    "dct_perturb",
    "pixel_perturb",
    "particles",
    "ghost_composite",
    "pip_composite",
    "rotate",
    "crop",
    "pad",
    "aspect_ratio_fill",
    "vignette",
    "zoom_breathing",
    "camera_jitter",
    "rotation_wobble",
    "random_zoom_jumps",
    "gate_weave",
    "brightness_flicker",
    "micro_cuts",
    "frame_ghosting",
    "time_trim",
    "audio_replace",
    "audio_reverb",
    "audio_phaser",
    "audio_noise",
    "audio_stereo_swap",
    "curves",
    "colorbalance_shadows",
    "colorbalance_midtones",
    "hue_saturation",
}
_COMBOS = {
    "probe-combo-dct-strong",
    "probe-combo-geometry",
    "probe-combo-jitter",
    "probe-combo-particles-cuts",
    "probe-combo-trim",
    "probe-combo-audio-replace",
    "probe-combo-audio-strong",
    "probe-combo-color-audio",
}
_CONTROL_EFFECTS = [
    "contrast",
    "gamma",
    "noise_grain",
    "crop_zoom",
    "segment_speed",
    "speed",
    "frame_repeat",
    "overlay",
    "audio_midrange",
    "audio_echo",
    "encoding",
]


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_document(name: str) -> dict[str, Any]:
    return _load(_CASES / name)


def _report() -> dict[str, Any]:
    return _load(_REPORTS / "probe.json")


def _effect_names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def test_probe_cases_load_and_cover_required_effects() -> None:
    """Both case files validate and carry every solo, combo and control case."""
    probe = _case_document("probe.json")
    overlay = _case_document("probe-overlay.json")
    assert "params" not in probe
    assert len(probe["cases"]) == 36
    assert len(overlay["cases"]) == 1

    cases = load_cases(_CASES / "probe.json") + load_cases(_CASES / "probe-overlay.json")
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids)) == 37
    assert all(case.attempts == (0,) for case in cases)
    assert all(case.effects for case in cases)

    probe_cases = {case["id"]: case for case in probe["cases"]}
    expected_solos = {f"probe-{effect.replace('_', '-')}" for effect in _SOLO_EFFECTS}
    actual_solos = set(probe_cases) - _COMBOS
    assert actual_solos == expected_solos
    assert set(probe_cases) & _COMBOS == _COMBOS
    for case_id, case in probe_cases.items():
        names = _effect_names(case)
        assert len(names) == len(set(names)), f"{case_id} duplicates an effect"
        if case_id in expected_solos:
            assert len(names) == 1
            assert case_id == f"probe-{names[0].replace('_', '-')}"
    for case_id in _COMBOS:
        assert len(_effect_names(probe_cases[case_id])) >= 2

    for path in (_CASES / "probe.json", _CASES / "probe-overlay.json"):
        text = path.read_text(encoding="utf-8")
        assert "/" not in text
        assert "/tmp" not in text
        assert ".mp4" not in text


def test_control_case_uses_all_nine_slots_at_maximum() -> None:
    """The overlay control keeps the v0.2 max-slot recipe and asset requirement."""
    control = _case_document("probe-overlay.json")["cases"][0]
    assert control["id"] == "probe-control-max-slots"
    assert control["attempts"] == [0]
    assert _effect_names(control) == _CONTROL_EFFECTS
    params = {effect["name"]: effect["params"] for effect in control["effects"]}
    assert params["contrast"] == {"contrast_min": 1.06, "contrast_max": 1.06}
    assert params["gamma"] == {"gamma_min": 1.06, "gamma_max": 1.06}
    assert params["crop_zoom"]["crop_zoom_max"] == 10.0
    assert params["segment_speed"]["factor_max"] == 1.1
    assert params["speed"]["speed_max"] == 1.05
    assert params["frame_repeat"]["frame_repeat_probability_max"] == 0.25
    overlay = params["overlay"]
    assert overlay["overlay_probability_max"] == 1.0
    assert overlay["overlay_chromakey_enabled"] is True
    assert overlay["overlay_require_asset"] is True
    assert params["encoding"]["crf_max"] == 28
    assert params["encoding"]["preset"] == "veryfast"
    assert control["effects"].index(  # type: ignore[attr-defined]
        next(effect for effect in control["effects"] if effect["name"] == "segment_speed")
    ) < control["effects"].index(
        next(effect for effect in control["effects"] if effect["name"] == "speed")
    )


def test_asset_backed_and_geometry_cases_are_effective() -> None:
    """Asset effects must run with required pools and aspect fill must resize."""
    cases = {case["id"]: case for case in _case_document("probe.json")["cases"]}

    def params(case_id: str, effect: str) -> dict[str, Any]:
        return next(
            entry["params"] for entry in cases[case_id]["effects"] if entry["name"] == effect
        )

    for case_id in ("probe-audio-replace", "probe-combo-audio-replace"):
        audio = params(case_id, "audio_replace")
        assert audio["audio_replace_probability_min"] == 1.0
        assert audio["audio_replace_probability_max"] == 1.0
        assert audio["audio_replace_required"] is True
        assert audio["audio_replace_channel_skip_min"] == 0.0
        assert audio["audio_replace_channel_skip_max"] == 0.0

    for case_id in ("probe-pip-composite", "probe-combo-particles-cuts"):
        assert params(case_id, "pip_composite")["pip_require_asset"] is True

    for case_id in ("probe-aspect-ratio-fill", "probe-combo-geometry"):
        fill = params(case_id, "aspect_ratio_fill")
        assert (fill["target_width"], fill["target_height"]) == (1080, 1080)
        assert fill["target_width"] * 1920 != fill["target_height"] * 1080


def test_probe_report_matrix_and_totals_are_consistent() -> None:
    """The committed matrix covers every case/video pair with allowed codes only."""
    report = _report()
    assert report["version"] == "v0.3.0"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert isinstance(report["judge_version"], str) and report["judge_version"]
    assert report["probe_cases"] == [
        "calibration/cases/v0.3.0/probe.json",
        "calibration/cases/v0.3.0/probe-overlay.json",
    ]
    assert report["not_probed"] == ["lut3d"]

    cases = {case["id"]: case for case in _case_document("probe.json")["cases"]}
    cases["probe-control-max-slots"] = _case_document("probe-overlay.json")["cases"][0]
    report_by_id = {case["case_id"]: case for case in report["cases"]}
    assert set(report_by_id) == set(cases)
    assert len(report_by_id) == 37

    code_totals: Counter[str] = Counter()
    for case_id, case in cases.items():
        row = report_by_id[case_id]
        names = _effect_names(case)
        assert row["effects"] == names
        assert row["params"] == {
            effect["name"]: {
                key: value for key, value in effect["params"].items() if "threshold" not in key
            }
            for effect in case["effects"]
        }
        assert row["kind"] == (
            "control"
            if case_id == "probe-control-max-slots"
            else "combo"
            if case_id.startswith("probe-combo-")
            else "solo"
        )
        matrix = row["matrix"]
        assert [entry["video_id"] for entry in matrix] == list(_TUNE_VIDEOS)
        assert row["comparisons"] == len(_TUNE_VIDEOS)
        passed = sum(1 for entry in matrix if entry["status"] == "passed")
        failed = sum(1 for entry in matrix if entry["status"] == "failed")
        skipped = sum(1 for entry in matrix if entry["status"] == "skipped")
        assert row["passed"] == passed
        assert row["failed"] == failed
        assert passed + failed + skipped == row["comparisons"]
        observed: Counter[str] = Counter()
        for entry in matrix:
            assert entry["category"] == entry["video_id"].split("/", 1)[0]
            assert entry["status"] in {"passed", "failed", "skipped"}
            assert set(entry["failure_codes"]) <= _ALLOWED_CODES
            observed.update(entry["failure_codes"])
        expected_codes = {code: observed.get(code, 0) for code in _ALLOWED_CODES}
        assert row["failure_codes"] == expected_codes
        incomplete = any(
            entry["status"] == "failed" and len(entry["failure_codes"]) == 1 for entry in matrix
        )
        assert row["candidate"] == (passed > 0 or incomplete)
        code_totals.update(expected_codes)

    assert report["totals"]["comparisons"] == sum(case["comparisons"] for case in report["cases"])
    assert report["totals"]["passed"] == sum(case["passed"] for case in report["cases"])
    assert report["totals"]["failed"] == sum(case["failed"] for case in report["cases"])
    assert report["totals"]["failure_codes"] == {
        code: code_totals.get(code, 0) for code in _ALLOWED_CODES
    }
    assert report["totals"]["comparisons"] == 37 * 8


def test_probe_report_control_overlay_and_external_facts() -> None:
    """Control/overlay facts and placeholder-only external paths are present."""
    report = _report()
    control = report["control"]
    assert control["case_id"] == "probe-control-max-slots"
    assert control["runs"] == 8
    assert control["overlay_applied_runs"] == 8
    assert control["decision"] == "apply"
    assert control["asset_id"] == "cal-a"
    assert re.fullmatch(r"[0-9a-f]{64}", control["manifest_sha256"])
    assert report["overlay"]["decisions"] == {"apply": 8}
    assert report["overlay"]["asset_ids"] == ["cal-a"]
    assert report["overlay"]["manifest_sha256"] == control["manifest_sha256"]

    external = report["external"]
    assert external["content_id_judge_version"] == report["judge_version"]
    for key in ("corpus_dir", "assets_dir", "content_id_dir", "ffmpeg_dir", "uv_cache_dir"):
        assert external[key].startswith("$")

    commands = report["rerun_commands"]
    assert len(commands) == 4
    assert sum("calibration sweep" in command for command in commands) == 2
    assert sum("calibration baseline" in command for command in commands) == 2
    sweep_commands = [command for command in commands if "calibration sweep" in command]
    assert all("VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS" in command for command in sweep_commands)
    assert all("$" in command for command in commands)


def test_probe_report_has_no_quality_tokens_or_absolute_paths() -> None:
    """Both committed reports stay compact and free of scores, media and paths."""
    json_path = _REPORTS / "probe.json"
    markdown_path = _REPORTS / "probe.md"
    assert json_path.stat().st_size < 200 * 1024
    assert markdown_path.stat().st_size < 100 * 1024
    for path in (json_path, markdown_path):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"
