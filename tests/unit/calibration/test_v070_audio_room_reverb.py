"""Committed v0.7.0 room reverb case and report invariants.

Reads only committed JSON and Markdown: no FFmpeg, corpus, network or judge.
Checks the three weak/medium/strong values, the honest no-candidate probe, the
technical precheck, strict size gate, the already-sent album and the
still-pending verdict.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases
from video_uniq_engine.schemas.effect.audio_params import AudioRoomReverbParams

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.7.0" / "audio-room-reverb.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.7.0"
_REPORT_JSON = _REPORTS / "audio-room-reverb.json"
_REPORT_MD = _REPORTS / "audio-room-reverb.md"
_LABELS = ("weak", "medium", "strong")
_TUNE = (
    "music/009",
    "music/010",
    "music/011",
    "music/022",
    "music/023",
    "voice/53_02_04",
    "voice/53_02_05",
    "voice/53_02_06",
)
_CODES = {"video_fingerprint_match", "audio_fingerprint_match"}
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
_SOURCE = 3_782_355
_MAX = 50_000_000
_LIMIT = 7_564_710


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cases() -> list[dict[str, Any]]:
    return _load(_CASES)["cases"]


def _report() -> dict[str, Any]:
    return _load(_REPORT_JSON)


def test_case_file_is_exactly_three_increasing_room_cases() -> None:
    """Three unique tune cases carry one room reverb with rising strength."""
    raw = _cases()
    assert len(raw) == 3
    loaded = load_cases(_CASES)
    assert [case.id for case in loaded] == [f"audio-room-reverb-{label}" for label in _LABELS]
    assert len({case.id for case in loaded}) == 3

    decays: list[float] = []
    pre_delays: list[float] = []
    mixes: list[float] = []
    for document in raw:
        assert document["attempts"] == [0]
        assert len(document["effects"]) == 1
        effect = document["effects"][0]
        assert effect["name"] == "audio_room_reverb"
        params = AudioRoomReverbParams.model_validate(effect["params"])
        assert params.audio_room_reverb_enabled is True
        assert params.audio_room_reverb_probability_min == 1.0
        assert params.audio_room_reverb_probability_max == 1.0
        assert params.audio_room_reverb_channel_skip_min == 0.0
        assert params.audio_room_reverb_channel_skip_max == 0.0
        assert params.audio_room_reverb_decay_min == params.audio_room_reverb_decay_max
        assert (
            params.audio_room_reverb_pre_delay_ms_min == params.audio_room_reverb_pre_delay_ms_max
        )
        assert params.audio_room_reverb_mix_min == params.audio_room_reverb_mix_max
        assert 0.1 <= params.audio_room_reverb_decay_min <= 0.6
        assert 5.0 <= params.audio_room_reverb_pre_delay_ms_min <= 60.0
        assert 0.1 <= params.audio_room_reverb_mix_min <= 0.4
        decays.append(params.audio_room_reverb_decay_min)
        pre_delays.append(params.audio_room_reverb_pre_delay_ms_min)
        mixes.append(params.audio_room_reverb_mix_min)
    assert len(set(decays)) == len(set(pre_delays)) == len(set(mixes)) == 3
    assert decays == sorted(decays) and mixes == sorted(mixes)
    assert decays == [0.15, 0.35, 0.6]
    assert pre_delays == [15.0, 30.0, 45.0]
    assert mixes == [0.15, 0.28, 0.4]


def test_case_file_has_no_paths_media_noise_or_duplicate_effects() -> None:
    """The case stays path-free and never names noise or replacement effects."""
    text = _CASES.read_text(encoding="utf-8").lower()
    for token in _FORBIDDEN_TOKENS:
        assert token not in text, token
    for document in _cases():
        names = [effect["name"] for effect in document["effects"]]
        assert names == ["audio_room_reverb"]
        params = document["effects"][0]["params"]
        assert "audio_replace" not in params and "audio_noise" not in params
        assert "asset" not in json.dumps(document).lower()


def test_report_matches_the_three_case_values() -> None:
    """The report mirrors the three cases with the exact applied parameters."""
    report = _report()
    assert report["version"] == "v0.7.0"
    assert report["work_order"] == "audio-room-reverb"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["review_clip"] == "voice/53_02_04"
    assert report["case_file"] == "calibration/cases/v0.7.0/audio-room-reverb.json"
    assert report["lever"] == {
        "kind": "audio_room_reverb",
        "effect": "audio_room_reverb",
        "slot": "audio",
        "selection_reason": report["lever"]["selection_reason"],
        "ladder_parameter": (
            "audio_room_reverb_decay, audio_room_reverb_pre_delay_ms, audio_room_reverb_mix"
        ),
    }
    values = report["values"]
    assert [value["label"] for value in values] == list(_LABELS)
    assert [value["strength_params"]["audio_room_reverb_decay"] for value in values] == [
        0.15,
        0.35,
        0.6,
    ]
    assert [value["strength_params"]["audio_room_reverb_pre_delay_ms"] for value in values] == [
        15.0,
        30.0,
        45.0,
    ]
    assert [value["strength_params"]["audio_room_reverb_mix"] for value in values] == [
        0.15,
        0.28,
        0.4,
    ]
    for value in values:
        assert value["case_id"] == f"audio-room-reverb-{value['label']}"
        assert value["effects"] == ["audio_room_reverb"]
        assert value["runs"] == 8 and value["successes"] == 8 and value["failures"] == 0
        params = AudioRoomReverbParams.model_validate(value["params"])
        assert params.audio_room_reverb_probability_min == 1.0
        assert params.audio_room_reverb_probability_max == 1.0
        assert params.audio_room_reverb_enabled is True
        assert params.audio_room_reverb_channel_skip_min == 0.0
        applied = value["applied"]
        assert applied["probability"] == 1.0 and applied["channel_skip"] == 0.0
        assert applied["audio"] == "modify"
        for key in ("decay", "pre_delay_ms", "mix"):
            assert applied[key] == round(applied[key], 6)
        assert applied["decay"] == value["strength_params"]["audio_room_reverb_decay"]
        assert applied["pre_delay_ms"] == value["strength_params"]["audio_room_reverb_pre_delay_ms"]
        assert applied["mix"] == value["strength_params"]["audio_room_reverb_mix"]
        assert not any(
            token in key for key in value["applied"] for token in ("asset", "replace", "dir")
        )


def test_report_probe_keeps_the_room_ladder_out_of_the_candidate_set() -> None:
    """Every value fails the judge, so the matrix has no audio candidate."""
    report = _report()
    probe = report["probe"]
    assert probe["judge_version"] == "2026-12-21.1"
    assert probe["renders"] == sum(value["runs"] for value in report["values"]) == 24
    assert probe["comparisons"] == probe["applied"] + probe["skipped"] == 24
    assert probe["failure_codes"] == dict.fromkeys(_CODES, probe["comparisons"])
    failed = sum(row[label]["failed"] for row in probe["matrix"] for label in _LABELS)
    assert failed == probe["comparisons"]
    assert all(row[label]["failed"] == 1 for row in probe["matrix"] for label in _LABELS)
    assert probe["audio_broken"] == probe["video_broken"] == probe["both_broken"] == 0
    assert probe["passed"] == 0 and "audio candidate" in probe["no_candidate_reason"]
    assert {row["video_id"] for row in probe["matrix"]} == set(_TUNE)


def test_broken_counters_follow_the_failure_codes_rule() -> None:
    """A comparison that kept a fingerprint is not broken, per the repo rule."""
    probe = _report()["probe"]
    comparisons = probe["comparisons"]
    codes = probe["failure_codes"]
    assert probe["audio_broken"] == comparisons - codes["audio_fingerprint_match"]
    assert probe["video_broken"] == comparisons - codes["video_fingerprint_match"]
    assert probe["both_broken"] <= min(probe["audio_broken"], probe["video_broken"])
    for row in probe["matrix"]:
        for label in _LABELS:
            cell = row[label]
            assert cell["audio_broken"] == 0
            assert cell["video_broken"] == 0
            assert cell["both_broken"] == 0
            assert cell["audio_broken"] <= cell["failed"]
            assert cell["video_broken"] <= cell["failed"]
    assert (
        sum(row[label]["audio_broken"] for row in probe["matrix"] for label in _LABELS)
        == (probe["audio_broken"])
    )
    assert (
        sum(row[label]["video_broken"] for row in probe["matrix"] for label in _LABELS)
        == (probe["video_broken"])
    )
    assert (
        sum(row[label]["both_broken"] for row in probe["matrix"] for label in _LABELS)
        == (probe["both_broken"])
    )


def test_report_precheck_and_strict_size_gate() -> None:
    """Every shown value passed the technical precheck and stays below L."""
    report = _report()
    precheck = report["precheck"]
    assert precheck["status"] == "pass"
    assert precheck["format"] == "1080x1920"
    assert precheck["video_unchanged"] is True
    assert precheck["audio_stream"] is True
    assert precheck["audio_level"] == "pass"
    assert precheck["original_audible_dominant"] is True
    assert precheck["speech_audible"] is True
    assert precheck["natural_reverb"] is True
    assert precheck["tail_not_extending"] is True
    assert precheck["no_noise"] is True
    assert precheck["no_replace"] is True
    assert precheck["frames"] == 3
    assert precheck["source_properties"]["sample_rate"] == 32000
    assert precheck["source_properties"]["channels"] == 2
    assert precheck["source_properties"]["channel_layout"] == "stereo"
    assert precheck["output_properties"] == precheck["source_properties"]

    size = report["size"]
    assert size["S"] == _SOURCE
    assert size["M"] == _MAX
    assert size["L"] == min(_MAX, 2 * _SOURCE) == _LIMIT
    for value in report["values"]:
        row = size["values"][value["label"]]
        assert row["actual"] < size["L"] < size["M"]
        assert row["actual"] < 2 * _SOURCE
        assert row["ratio_source"] < 1.0
        assert row["ratio_limit"] < 1.0
        assert row["status"] == "pass"
        assert row["cap_hit"] is False
    assert size["all_renders"]["count"] == 24
    assert size["all_renders"]["all_under_limit"] is True
    assert size["all_renders"]["cap_hits"] == 0


def test_report_album_is_sent_once_and_no_verdict_is_invented() -> None:
    """One three-file album was sent; the verdict stays pending and is not invented."""
    report = _report()
    album = report["album"]
    assert album["sent"] is True
    assert album["message_ids"] == [1986]
    assert album["batches"] == 1
    assert len(album["files"]) == 3
    assert len(album["messages"]) == 1
    assert album["messages"][0]["kind"] == "album"
    assert album["messages"][0]["id"] == 1986
    assert album["messages"][0]["files"] == album["files"]
    assert album["files"] == [
        "audio-room-reverb-weak/voice_53_02_04",
        "audio-room-reverb-medium/voice_53_02_04",
        "audio-room-reverb-strong/voice_53_02_04",
    ]
    caption = " ".join(album["captions"])
    for needle in (
        "audio_room_reverb",
        "слабый",
        "средний",
        "сильный",
        "ок / перебор / херня",
        "decay 0.1–0.6",
        "pre_delay 5–60",
        "mix 0.1–0.4",
        "decay 0.15",
        "decay 0.35",
        "decay 0.6",
    ):
        assert needle in caption
    assert "voice/53_02_04" in caption
    assert report["verdicts"] == []
    assert report["rejected_effects"] == []
    assert report["status"] == "awaiting_verdict"


def test_committed_reports_are_compact_and_free_of_forbidden_tokens() -> None:
    """Both reports respect size limits, token policy and external placeholders."""
    assert _REPORT_JSON.stat().st_size < 200_000
    assert _REPORT_MD.stat().st_size < 100_000
    for path in (_CASES, _REPORT_JSON, _REPORT_MD):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, (path.name, token)
    report = _report()
    assert report["status"] == "awaiting_verdict"
    assert report["verdicts"] == []
    assert report["external"]["sweep_dir"].startswith("$OUT/")
    assert report["rerun_commands"] and all(
        "$CORPUS_DIR" in item for item in report["rerun_commands"]
    )
    markdown = _REPORT_MD.read_text(encoding="utf-8")
    assert "audio_room_reverb" in markdown
    assert "decay `0.1–0.6`" in markdown
    assert "awaiting_verdict" in markdown
    assert "1986" in markdown
