"""Committed v0.3.0 ladder, control and album evidence invariants."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.3.0"
_V02_CASES = _ROOT / "calibration" / "cases" / "v0.2.0"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.3.0"
_SLOTS = (
    "color",
    "grain",
    "microgeometry",
    "overlay",
    "audio",
    "segment_speed",
    "speed",
    "frame_repeat",
    "encoding",
)
_LADDER_SPECS = {
    "aspect_ratio_fill": ("microgeometry", "target_height", 1080.0, 1600.0),
    "audio_replace": ("audio", "audio_replace_probability", 0.4, 1.0),
    "brightness_flicker": ("color", "brightness_flicker_amplitude", 0.05, 0.5),
    "curves": ("color", "curves_probability", 0.25, 1.0),
    "pad": ("microgeometry", "pad", 5.0, 100.0),
    "pip_composite": ("microgeometry", "pip_scale", 0.1, 0.8),
    "rotate": ("microgeometry", "rotate", 2.0, 12.0),
    "rotation_wobble": ("microgeometry", "rotation_wobble_depth", 2.0, 10.0),
}
_SPOT_CASES = {
    "spot-combo-color-audio",
    "spot-combo-geometry",
    "spot-combo-jitter",
    "spot-combo-particles-cuts",
}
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
_SAMPLE_VIDEOS = ("voice/53_02_04", "music/022")
_SLOT_EFFECTS = {
    "contrast",
    "gamma",
    "noise_grain",
    "crop_zoom",
    "overlay",
    "audio_midrange",
    "audio_echo",
    "segment_speed",
    "speed",
    "frame_repeat",
    "encoding",
}
_FORBIDDEN_TOKENS = (
    "ssim",
    "psnr",
    "vmaf",
    "face",
    "score",
    "threshold",
    "similarity",
    "quality",
    "/home/",
    "/tmp/",
    ".mp4",
    "base64",
    "@",
)
_VERDICT = "ок / перебор / херня"


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_document(name: str) -> dict[str, Any]:
    return _load(_CASES / name)


def _effect_names(case: dict[str, Any]) -> list[str]:
    return [effect["name"] for effect in case["effects"]]


def _params(case: dict[str, Any], name: str) -> dict[str, Any]:
    return next(effect["params"] for effect in case["effects"] if effect["name"] == name)


def _parameter_value(params: dict[str, Any], parameter: str) -> float:
    if parameter in params:
        return float(params[parameter])
    return float(params[f"{parameter}_min"])


def _value_endpoint(value: dict[str, Any], parameter: str) -> float:
    return _parameter_value(value["effects"][0]["params"], parameter)


def _counter_totals(document: Any) -> list[dict[str, int]]:
    triples: list[dict[str, int]] = []
    if isinstance(document, dict):
        if {"runs", "successes", "failures"} <= set(document):
            triples.append({key: int(document[key]) for key in ("runs", "successes", "failures")})
        for value in document.values():
            triples.extend(_counter_totals(value))
    elif isinstance(document, list):
        for value in document:
            triples.extend(_counter_totals(value))
    return triples


def test_case_documents_load_and_cover_candidates() -> None:
    ladders = _case_document("ladders.json")["cases"]
    control = _case_document("control.json")["cases"]
    cases = load_cases(_CASES / "ladders.json") + load_cases(_CASES / "control.json")
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids)) == 37
    assert all(case.attempts == (0,) for case in cases)
    assert (len(ladders), len(control)) == (36, 1)
    solo = {_effect_names(item)[0] for item in ladders if item["id"].startswith("ladder-")}
    assert solo == set(_LADDER_SPECS)
    assert {item["id"] for item in ladders if item["id"].startswith("spot-")} == set(_SPOT_CASES)
    for item in ladders:
        names = _effect_names(item)
        assert len(names) == len(set(names)), f"{item['id']} duplicates an effect"
        if item["id"].startswith("ladder-"):
            assert len(names) == 1
        else:
            assert len(names) >= 2
    for path in (_CASES / "ladders.json", _CASES / "control.json"):
        assert "/" not in path.read_text(encoding="utf-8")


def test_ladder_values_cover_strength_range() -> None:
    cases = _case_document("ladders.json")["cases"]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in cases:
        if item["id"].startswith("ladder-"):
            grouped.setdefault(_effect_names(item)[0], []).append(item)
    assert set(grouped) == set(_LADDER_SPECS)
    for effect_name, values in grouped.items():
        slot, parameter, low, high = _LADDER_SPECS[effect_name]
        assert slot in _SLOTS
        slug = effect_name.replace("_", "-")
        assert len(values) == 4
        assert all(item["id"].startswith(f"ladder-{slug}-") for item in values)
        endpoints = sorted(
            _parameter_value(_params(item, effect_name), parameter) for item in values
        )
        assert (endpoints[0], endpoints[-1]) == (low, high)
        for item in values:
            params = _params(item, effect_name)
            if f"{parameter}_min" in params:
                assert params[f"{parameter}_min"] == params[f"{parameter}_max"]


def test_control_uses_nine_slots_and_engine_order() -> None:
    control = _case_document("control.json")["cases"][0]
    assert (control["id"], control["attempts"]) == ("control-max-slots", [0])
    names = _effect_names(control)
    assert len(names) == len(set(names)) == 30
    assert names[0] == "audio_replace"
    assert names[-1] == "encoding"
    assert set(names) >= _SLOT_EFFECTS
    assert set(names) >= {"rotate", "crop", "pad", "aspect_ratio_fill", "pip_composite"}
    assert _params(control, "rotate")["rotate_max"] == 15.0
    pip = _params(control, "pip_composite")
    assert pip["pip_scale_min"] == pip["pip_scale_max"] == 0.1
    segment_speed = _params(control, "segment_speed")
    assert (segment_speed["intensity_min"], segment_speed["intensity_max"]) == (0.04, 0.08)
    v02 = _load(_V02_CASES / "control.json")["cases"][0]
    for effect in v02["effects"]:
        assert _params(control, effect["name"]) == effect["params"], effect["name"]
    assert names.index("contrast") < names.index("gamma") < names.index("curves")
    assert _params(control, "audio_replace")["audio_replace_required"] is True
    assert "micro_cuts" not in names
    assert names.index("segment_speed") < names.index("speed")
    assert names.index("segment_speed") < names.index("frame_repeat")
    overlay = _params(control, "overlay")
    assert overlay["overlay_probability_max"] == 1.0
    assert overlay["overlay_require_asset"] is True
    assert _params(control, "encoding")["crf_max"] == 28


def _assert_ready_probe(evidence: dict[str, Any]) -> None:
    probe = _load(_REPORTS / "probe.json")
    candidates = {case["case_id"]: case["kind"] for case in probe["cases"] if case["candidate"]}
    expected = {f"probe-{effect.replace('_', '-')}" for effect in _LADDER_SPECS} | {
        f"probe-combo-{name}" for name in ("color-audio", "geometry", "jitter", "particles-cuts")
    }
    assert set(candidates) == expected
    solo = {
        case_id.removeprefix("probe-").replace("-", "_")
        for case_id, kind in candidates.items()
        if kind == "solo"
    }
    assert solo == set(_LADDER_SPECS)
    assert evidence["probe"]["judge_version"] == probe["judge_version"]
    assert evidence["probe"]["file"] == "calibration/reports/v0.3.0/probe.json"
    assert set(evidence["probe"]["candidate_case_ids"]) == expected


def _assert_ready_ladders(evidence: dict[str, Any]) -> None:
    cases_by_id = {item["id"]: item for item in _case_document("ladders.json")["cases"]}
    assert len(evidence["ladders"]) == len(_LADDER_SPECS)
    for ladder in evidence["ladders"]:
        slot, parameter, low, high = _LADDER_SPECS[ladder["effect"]]
        assert (ladder["slot"], ladder["ladder_parameter"]) == (slot, parameter)
        assert ladder["family_id"] == "family/" + ladder["effect"].replace("_", "-")
        values = ladder["values"]
        assert 4 <= len(values) <= 6
        for key in ("runs", "successes", "failures"):
            assert ladder[key] == sum(value[key] for value in values)
        for value in values:
            assert value["effects"] == cases_by_id[value["case_id"]]["effects"]
            assert value["runs"] == 8
        observed = sorted(_value_endpoint(value, parameter) for value in values)
        assert (observed[0], observed[-1]) == (low, high)


def _assert_no_candidates(evidence: dict[str, Any]) -> None:
    assert evidence["status"] == "no_candidates"
    assert (evidence["ladders"], evidence["spot_checks"], evidence["control"]) == ([], [], None)
    assert evidence["album"]["sent"] is False
    assert evidence["album"]["case_ids"] == []
    assert evidence["needs_decision"]


def test_evidence_links_probe_and_ladders() -> None:
    evidence = _load(_REPORTS / "evidence.json")
    assert {
        "version",
        "corpus_manifest",
        "split",
        "status",
        "probe",
        "ladders",
        "spot_checks",
        "control",
        "overlay",
        "album",
        "blockers",
        "needs_decision",
        "external",
        "rerun_commands",
    } <= set(evidence)
    assert (evidence["version"], evidence["split"]) == ("v0.3.0", "tune")
    assert evidence["corpus_manifest"] == "calibration/corpus/manifest.json"
    if evidence["status"] == "no_candidates":
        _assert_no_candidates(evidence)
        return
    assert evidence["status"] in {"ready", "needs-decision"}
    _assert_ready_probe(evidence)
    _assert_ready_ladders(evidence)
    if evidence["status"] == "needs-decision":
        assert evidence["blockers"]
        assert evidence["needs_decision"]


def test_evidence_control_spot_album_and_external() -> None:
    evidence = _load(_REPORTS / "evidence.json")
    if evidence["status"] == "no_candidates":
        return
    spots = {item["case_id"] for item in evidence["spot_checks"]}
    assert spots == set(_SPOT_CASES)
    assert all(len(item["effects"]) >= 2 for item in evidence["spot_checks"])
    for spot in evidence["spot_checks"]:
        assert tuple(spot["videos"]) == _TUNE_VIDEOS
        assert tuple(spot["sample_videos"]) == _SAMPLE_VIDEOS
        assert spot["runs"] == len(spot["videos"])
    control = evidence["control"]
    assert (control["case_id"], control["slots"]) == ("control-max-slots", list(_SLOTS))
    assert control["effects"] == _effect_names(_case_document("control.json")["cases"][0])
    assert control["status"] == evidence["status"]
    assert control["params_source"] == "calibration/cases/v0.2.0/control.json"
    assert control["pip_scale"] == 0.1
    assert control["overlay_applied_runs"] == control["successes"]
    assert control["external_output"] is True
    assert evidence["overlay"]["decisions"] == {"apply": control["successes"]}
    assert evidence["overlay"]["skip_reasons"] == {}
    assert evidence["overlay"]["asset_ids"] == ["cal-a"]
    assert len(evidence["overlay"]["manifest_sha256"]) == 1
    if control["status"] == "needs-decision":
        assert control["failures"] == len(control["qc_failures"]) >= 1
        assert control["failed_checks"] == ["frame_count"]
        for failure in control["qc_failures"]:
            assert failure["failed_checks"] == ["frame_count"]
            assert failure["frame_count_delta"] == abs(
                failure["expected_frame_count"] - failure["actual_frame_count"]
            )
            assert failure["frame_count_delta"] > failure["frame_count_tolerance"]
            assert failure["segment_count"] > 0
            assert isinstance(failure["speed_applied"], bool)
        assert evidence["blockers"][0]["code"] == "control_frame_count_qc_failed"
        assert evidence["blockers"][0]["videos"] == [
            failure["video_id"] for failure in control["qc_failures"]
        ]
        assert evidence["blockers"][0]["cause"]
        assert evidence["needs_decision"][0]["code"] == "control_frame_count_qc_failed"
        assert evidence["needs_decision"][0]["options"] == [
            "accepted_exception",
            "engine_frame_timing_fix",
            "revert_pip_scale",
        ]
    album = evidence["album"]
    assert album["sent"] is True
    assert album["control_caption"].startswith("control-max-slots")
    assert _VERDICT in album["control_caption"]
    if control["status"] == "needs-decision":
        assert "status needs-decision" in album["control_caption"]
    captions = album["captions"]
    assert len(captions) == len(evidence["ladders"]) * 4
    assert all(_VERDICT in caption for caption in captions)
    assert all("voice" in caption and "music" in caption for caption in captions)
    for ladder in evidence["ladders"]:
        for value in ladder["values"]:
            assert any(value["case_id"] in caption for caption in captions)
    assert set(album["case_ids"]) == {
        value["case_id"] for ladder in evidence["ladders"] for value in ladder["values"]
    } | spots | {"control-max-slots"}
    revised_ids = {
        value["case_id"]
        for ladder in evidence["ladders"]
        if ladder["effect"] == "pip_composite"
        for value in ladder["values"]
    } | {"control-max-slots"}
    assert album["revised_sent"] is True
    assert album["revised_messages_sent"] == len(revised_ids) == 5
    assert set(album["revised_case_ids"]) == revised_ids
    assert len(album["revised_captions"]) == 5
    assert all(
        caption.startswith("исправленная версия после ревью")
        and _VERDICT in caption
        and "voice" in caption
        and "music" in caption
        for caption in album["revised_captions"]
    )
    assert album["revised_superseded_case_ids"] == (
        ["control-max-slots"] if control["status"] == "needs-decision" else []
    )
    if control["status"] == "needs-decision":
        assert album["control_correction_sent"] is True
        assert album["control_correction_messages_sent"] == 1
        assert album["control_correction_case_ids"] == ["control-max-slots"]
        assert album["control_correction_caption"].startswith("исправленная версия после ревью 2")
        assert _VERDICT in album["control_correction_caption"]
    for key, value in evidence["external"].items():
        if key == "content_id_judge_version":
            assert value == evidence["probe"]["judge_version"]
        else:
            assert value.startswith("$"), key
    assert len(evidence["rerun_commands"]) == 2
    assert all("$" in command for command in evidence["rerun_commands"])


def test_evidence_counters_and_forbidden_tokens() -> None:
    evidence = _load(_REPORTS / "evidence.json")
    for triple in _counter_totals(evidence):
        assert triple["runs"] == triple["successes"] + triple["failures"]
    paths = (_REPORTS / "evidence.json", _REPORTS / "evidence.md")
    assert paths[0].stat().st_size < 200 * 1024
    assert paths[1].stat().st_size < 100 * 1024
    for path in paths:
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, f"{path.name} contains {token!r}"
