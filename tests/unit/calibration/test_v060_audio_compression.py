"""Committed v0.6.0 compression case and report invariants.

Reads only committed JSON and Markdown: no FFmpeg, corpus, network or judge.
Checks the three weak/medium/strong values, the honest no-candidate probe, the
technical precheck, strict size gate, the already-sent album and the received
strong verdict.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.cases import load_cases
from video_uniq_engine.schemas.effect.audio_params import AudioCompressionParams

_ROOT = Path(__file__).resolve().parents[3]
_CASES = _ROOT / "calibration" / "cases" / "v0.6.0" / "audio-compression.json"
_REPORTS = _ROOT / "calibration" / "reports" / "v0.6.0"
_REPORT_JSON = _REPORTS / "audio-compression.json"
_REPORT_MD = _REPORTS / "audio-compression.md"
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


def test_case_file_is_exactly_three_increasing_compression_cases() -> None:
    """Three unique tune cases carry one compressor with increasing strength."""
    raw = _cases()
    assert len(raw) == 3
    loaded = load_cases(_CASES)
    assert [case.id for case in loaded] == [f"audio-compression-{label}" for label in _LABELS]
    assert len({case.id for case in loaded}) == 3

    thresholds: list[float] = []
    ratios: list[float] = []
    makeups: list[float] = []
    attacks: list[float] = []
    releases: list[float] = []
    for document in raw:
        assert document["attempts"] == [0]
        assert len(document["effects"]) == 1
        effect = document["effects"][0]
        assert effect["name"] == "audio_compression"
        params = AudioCompressionParams.model_validate(effect["params"])
        assert params.audio_compression_enabled is True
        assert params.audio_compression_probability_min == 1.0
        assert params.audio_compression_probability_max == 1.0
        assert params.audio_compression_channel_skip_min == 0.0
        assert params.audio_compression_channel_skip_max == 0.0
        assert (
            params.audio_compression_threshold_db_min == params.audio_compression_threshold_db_max
        )
        assert params.audio_compression_ratio_min == params.audio_compression_ratio_max
        assert params.audio_compression_attack_ms_min == params.audio_compression_attack_ms_max
        assert params.audio_compression_release_ms_min == params.audio_compression_release_ms_max
        assert params.audio_compression_makeup_db_min == params.audio_compression_makeup_db_max
        assert -30.0 <= params.audio_compression_threshold_db_min <= -5.0
        assert 1.5 <= params.audio_compression_ratio_min <= 6.0
        assert 5.0 <= params.audio_compression_attack_ms_min <= 50.0
        assert 50.0 <= params.audio_compression_release_ms_min <= 400.0
        assert 0.0 <= params.audio_compression_makeup_db_min <= 6.0
        thresholds.append(params.audio_compression_threshold_db_min)
        ratios.append(params.audio_compression_ratio_min)
        makeups.append(params.audio_compression_makeup_db_min)
        attacks.append(params.audio_compression_attack_ms_min)
        releases.append(params.audio_compression_release_ms_min)
    assert thresholds == sorted(thresholds, reverse=True) and len(set(thresholds)) == 3
    assert ratios == sorted(ratios) and len(set(ratios)) == 3
    assert makeups == sorted(makeups) and len(set(makeups)) == 3
    assert attacks == [25.0, 10.0, 5.0]
    assert releases == [250.0, 120.0, 60.0]
    assert thresholds == [-12.0, -18.0, -24.0]
    assert ratios == [2.0, 3.5, 5.0]
    assert makeups == [0.5, 2.0, 4.0]


def test_case_file_has_no_paths_media_noise_or_duplicate_effects() -> None:
    """The case stays path-free and never names noise or replacement effects."""
    text = _CASES.read_text(encoding="utf-8").lower()
    for token in _FORBIDDEN_TOKENS:
        assert token not in text, token
    for document in _cases():
        names = [effect["name"] for effect in document["effects"]]
        assert names == ["audio_compression"]
        params = document["effects"][0]["params"]
        assert "audio_replace" not in params and "audio_noise" not in params
        assert "asset" not in json.dumps(document).lower()


def test_report_matches_the_three_case_values() -> None:
    """The report mirrors the three cases with the exact applied parameters."""
    report = _report()
    assert report["version"] == "v0.6.0"
    assert report["corpus_manifest"] == "calibration/corpus/manifest.json"
    assert report["split"] == "tune"
    assert report["review_clip"] == "voice/53_02_04"
    assert report["case_file"] == "calibration/cases/v0.6.0/audio-compression.json"
    assert report["lever"]["kind"] == "audio_compression"
    assert report["lever"]["effect"] == "audio_compression"
    assert report["lever"]["slot"] == "audio"
    assert report["lever"]["ladder_parameter"] == (
        "audio_compression_threshold_db, audio_compression_ratio, audio_compression_makeup_db"
    )
    values = report["values"]
    assert [value["label"] for value in values] == list(_LABELS)
    assert [value["strength_params"]["audio_compression_threshold_db"] for value in values] == [
        -12.0,
        -18.0,
        -24.0,
    ]
    assert [value["strength_params"]["audio_compression_ratio"] for value in values] == [
        2.0,
        3.5,
        5.0,
    ]
    assert [value["strength_params"]["audio_compression_makeup_db"] for value in values] == [
        0.5,
        2.0,
        4.0,
    ]
    for value in values:
        assert value["case_id"] == f"audio-compression-{value['label']}"
        assert value["effects"] == ["audio_compression"]
        assert value["runs"] == 8 and value["successes"] == 8 and value["failures"] == 0
        params = AudioCompressionParams.model_validate(value["params"])
        assert params.audio_compression_probability_min == 1.0
        assert params.audio_compression_probability_max == 1.0
        assert params.audio_compression_enabled is True
        assert params.audio_compression_channel_skip_min == 0.0
        applied = value["applied"]
        assert applied["probability"] == 1.0 and applied["channel_skip"] == 0.0
        assert applied["audio"] == "modify"
        for key in ("threshold_db", "ratio", "attack_ms", "release_ms", "makeup_db"):
            assert applied[key] == round(applied[key], 6)
        assert applied["threshold_db"] == value["strength_params"]["audio_compression_threshold_db"]
        assert applied["ratio"] == value["strength_params"]["audio_compression_ratio"]
        assert applied["makeup_db"] == value["strength_params"]["audio_compression_makeup_db"]


def test_probe_matrix_aggregates_every_comparison_as_kept_fingerprints() -> None:
    """The probe totals 24 non-blocking misses and zero broken fingerprints."""
    probe = _report()["probe"]
    assert probe["judge_version"] == "2026-12-21.1"
    assert set(probe["failure_codes"]) == _CODES
    assert probe["failure_codes"] == {
        "video_fingerprint_match": 24,
        "audio_fingerprint_match": 24,
    }

    by_video = {row["video_id"]: row for row in probe["matrix"]}
    assert tuple(sorted(by_video)) == _TUNE
    cells = [by_video[video][label] for video in _TUNE for label in _LABELS]
    assert len(cells) == probe["comparisons"] == 24
    assert sum(cell["passed"] for cell in cells) == probe["passed"] == 0
    assert sum(cell["failed"] for cell in cells) == probe["failed"] == 24
    for counter in ("audio_broken", "video_broken", "both_broken"):
        assert sum(cell[counter] for cell in cells) == probe[counter] == 0
    assert probe["renders"] == probe["applied"] == 24
    assert probe["skipped"] == 0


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
    assert precheck["no_noise"] is True
    assert precheck["no_replace"] is True
    assert precheck["frames"] == 3
    assert precheck["source_properties"]["sample_rate"] == 32000
    assert precheck["source_properties"]["channels"] == 2
    assert precheck["source_properties"]["channel_layout"] == "stereo"
    assert precheck["source_properties"]["fps"] == 24.0
    assert precheck["source_properties"]["duration_s"] == 5.167

    size = report["size"]
    assert size["S"] == _SOURCE
    assert size["M"] == _MAX
    assert size["L"] == min(_MAX, 2 * _SOURCE) == _LIMIT
    for value in report["values"]:
        row = size["values"][value["label"]]
        assert row["actual"] < size["L"] < size["M"]
        assert row["ratio_source"] < 1.0
        assert row["ratio_limit"] < 1.0
        assert row["status"] == "pass"
        assert row["cap_hit"] is False
    assert size["all_renders"]["count"] == 24
    assert size["all_renders"]["all_under_limit"] is True
    assert size["all_renders"]["cap_hits"] == 0


def test_report_album_is_sent_once_and_no_verdict_is_invented() -> None:
    """One three-file album was sent; the verbatim verdict is still pending."""
    report = _report()
    album = report["album"]
    assert album["sent"] is True
    assert album["message_ids"] == [1972]
    assert album["batches"] == 1
    assert len(album["files"]) == 3
    assert len(album["messages"]) == 1
    assert album["messages"][0]["kind"] == "album"
    assert album["messages"][0]["id"] == 1972
    caption = " ".join(album["captions"])
    for needle in (
        "audio_compression",
        "слабый",
        "средний",
        "сильный",
        "ок / перебор / херня",
        "threshold -30…-5 дБ",
        "ratio 1.5–6.0",
        "makeup 0–6 дБ",
    ):
        assert needle in caption
    assert "voice/53_02_04" in caption
    assert len(report["verdicts"]) == 1
    verdict = report["verdicts"][0]
    assert verdict["case_id"] == "audio-compression-strong"
    assert verdict["verdict"] == verdict["quote"] == "Одобряю самый сильный"
    assert verdict["date"] == "2026-12-31"
    assert verdict["album_message_id"] == 1972
    assert verdict["accepted"] is True and verdict["rejected"] is False
    assert report["rejected_effects"] == []
    assert report["status"] == "verdict_received"


def test_committed_reports_are_compact_and_free_of_forbidden_tokens() -> None:
    """Both reports respect size limits, token policy and external placeholders."""
    assert _REPORT_JSON.stat().st_size < 200_000
    assert _REPORT_MD.stat().st_size < 100_000
    for path in (_CASES, _REPORT_JSON, _REPORT_MD):
        text = path.read_text(encoding="utf-8").lower()
        for token in _FORBIDDEN_TOKENS:
            assert token not in text, (path.name, token)
    report = _report()
    assert report["status"] == "verdict_received"
    assert report["external"]["sweep_dir"].startswith("$OUT/")
    assert report["rerun_commands"] and all(
        "$CORPUS_DIR" in item for item in report["rerun_commands"]
    )
    markdown = _REPORT_MD.read_text(encoding="utf-8")
    assert "audio_compression" in markdown
    assert "-30..-5" in markdown and "1.5–6.0" in markdown
    assert "verdict_received" in markdown
    assert "Одобряю самый сильный" in markdown
