"""Committed v0.4.0 rejected admission: verdict facts, frozen v0.3.0 state."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from video_uniq_engine import __version__
from video_uniq_engine.calibration.baseline_common import (
    DEFAULT_APPROVALS_PATH,
    load_approvals,
)
from video_uniq_engine.render.channel_profiles import CHANNEL_SLOTS, SLOT_OPTIONS
from video_uniq_engine.render.profile_family_data import FAMILIES

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "calibration" / "reports"
V040 = REPORTS / "v0.4.0"
SUMMARY_JSON = V040 / "summary.json"
SUMMARY_MD = V040 / "summary.md"
PROBE_JSON = V040 / "probe.json"
COMBO_JSON = V040 / "combo.json"
EVIDENCE_JSON = V040 / "evidence.json"
V030 = REPORTS / "v0.3.0"
V030_SUMMARY = V030 / "summary.json"
APPROVALS = ROOT / "calibration" / "approvals"
V01_APPROVAL = APPROVALS / "v0.1.0.json"
V02_APPROVAL = APPROVALS / "v0.2.0.json"
V030_APPROVAL = APPROVALS / "v0.3.0.json"
V040_APPROVAL = APPROVALS / "v0.4.0.json"
SKILL = ROOT / ".opencode" / "skills" / "effect-admission" / "SKILL.md"
QUOTE = "ничего не слышно, даже на самой слабой версии, слишком сильный шум"
_FORBIDDEN = (
    "ssim",
    "psnr",
    "vmaf",
    "face_preservation",
    "face_crop",
    "/home/",
    ".mp4",
    "base64",
    "score",
    "threshold",
    "similarity",
)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _summary() -> dict[str, Any]:
    return _load(SUMMARY_JSON)


def _assert_forbidden(path: Path) -> None:
    text = path.read_text(encoding="utf-8").lower()
    for token in _FORBIDDEN:
        assert token not in text, (path.name, token)


def test_summary_records_rejected_verdict_verbatim() -> None:
    """The summary keeps the user verdict, params and rejected outcome."""
    summary = _summary()
    verdict = summary["verdict"]
    assert summary["status"] == "rejected"
    assert summary["version"] == "0.4.0"
    assert summary["date"] == "2026-12-28"
    assert summary["review_clip"] == "voice/53_02_04"
    assert summary["split"] == "tune"
    assert summary["frame_format"] == {
        "width": 1080,
        "height": 1920,
        "aspect": "9:16",
    }
    assert verdict["verdict"] == "херня"
    assert verdict["quote"] == QUOTE
    assert verdict["date"] == "2026-12-28"
    assert verdict["album_message_id"] == 1945
    assert verdict["review_clip"] == "voice/53_02_04"
    assert verdict["interpretation"] == "rejected_wholly"
    assert verdict["rule"] == "R60-R66"
    assert verdict["weakest_value_rejected"] is True
    assert verdict["upper_bound_lowered"] is False
    assert verdict["resend"] is False
    assert verdict["admission_outcome"] == "rejected"
    assert verdict["release_started"] is False
    values = {value["label"]: value for value in verdict["values"]}
    assert sorted(values) == ["medium", "strong", "weak"]
    for label, strength in (("weak", 0.4), ("medium", 0.7), ("strong", 1.0)):
        value = values[label]
        assert value["strength"] == strength
        assert value["probability"] == 1.0
        assert value["channel_skip"] == 0.0
        assert value["params"]["audio_replace_probability_min"] == 1.0
        assert value["params"]["audio_replace_probability_max"] == 1.0
        assert value["params"]["audio_replace_channel_skip_min"] == 0.0
        assert value["params"]["audio_replace_channel_skip_max"] == 0.0
        assert value["params"]["audio_replace_strength_min"] == strength
        assert value["params"]["audio_replace_strength_max"] == strength
    assert summary["approved_family_ids"] == []
    assert summary["approved_profile_ids"] == []
    assert summary["approval"] is None
    assert summary["release_status"] == "skipped_rejected"
    assert summary["release"] == {
        "version": "0.4.0",
        "started": False,
        "held_out_runs": 0,
        "tag": None,
        "reason": ("audio_replace rejected; no v0.4.0 approval and no accepted profiles"),
    }
    assert (ROOT / summary["evidence"]).is_file()


def test_summary_keeps_probe_facts_matching_committed_report() -> None:
    """Probe counts, candidates and QC match the committed probe report."""
    summary = _summary()["probe"]
    probe = _load(PROBE_JSON)
    assert summary["path"] == "calibration/reports/v0.4.0/probe.json"
    assert summary["judge_version"] == probe["judge_version"] == "2026-12-21.1"
    assert (
        summary["counts"]
        == probe["counts"]
        == {
            "cases": 21,
            "videos": 8,
            "comparisons": 168,
        }
    )
    assert summary["totals"] == probe["totals"]
    assert summary["totals"] == {
        "comparisons": 168,
        "passed": 0,
        "failed": 168,
        "unverified": 0,
        "judge_errors": 0,
        "render_errors": 0,
        "failure_codes": {
            "video_fingerprint_match": 168,
            "audio_fingerprint_match": 159,
        },
    }
    candidates = summary["audio_fingerprint_candidates"]
    assert candidates["probe-audio-replace-medium"]["audio_fingerprint_match"] == 7
    assert candidates["probe-audio-replace-strong"]["audio_fingerprint_match"] == 5
    assert candidates["probe-combo-audio-replace-eq"]["audio_fingerprint_match"] == 3
    assert summary["cases_with_audio_fingerprint_8_of_8"] == 18
    assert summary["skips"] == probe["skips"]["total"] == {"nyquist_exceeded": 3}
    assert summary["qc"] == probe["qc"] == {"runs": 168, "passed": 168, "failed": 0}
    for label in ("weak", "medium", "strong"):
        assert probe["audio_replace"][label]["applied"] == 8
        assert summary["audio_replace_applied"][label] == "8/8"


def test_summary_keeps_combo_facts_and_zero_both_broken() -> None:
    """Combo counts match the committed report and both_broken stays 0/32."""
    summary = _summary()["combo"]
    combo = _load(COMBO_JSON)
    assert summary["path"] == "calibration/reports/v0.4.0/combo.json"
    assert summary["judge_version"] == combo["judge_version"] == "2026-12-21.1"
    assert (
        summary["counts"]
        == combo["counts"]
        == {
            "cases": 4,
            "videos": 8,
            "comparisons": 32,
        }
    )
    assert summary["totals"] == combo["totals"]
    assert summary["totals"] == {
        "comparisons": 32,
        "passed": 0,
        "failed": 32,
        "unverified": 0,
        "judge_errors": 0,
        "render_errors": 0,
        "failure_codes": {
            "audio_fingerprint_match": 12,
            "video_fingerprint_match": 32,
        },
    }
    assert summary["both_broken"] == {"comparisons": 32, "count": 0}
    assert combo["both_fingerprints"]["comparisons"] == 32
    assert combo["both_fingerprints"]["both_broken"] == 0
    expected = {
        "combo-v040-audio-solo": (7, 0, 0),
        "combo-v040-audio-rotate-wobble": (5, 0, 0),
        "combo-v040-audio-self-blur": (2, 0, 0),
        "combo-v040-audio-all-video": (6, 0, 0),
    }
    reported = {case["case_id"]: case for case in combo["cases"]}
    broken = summary["broken_counts"]
    for case_id, (audio, video, both) in expected.items():
        counts = broken[case_id]
        assert counts == {
            "audio_broken": audio,
            "video_broken": video,
            "both_broken": both,
        }
        assert reported[case_id]["audio_broken"] == audio
        assert reported[case_id]["video_broken"] == video
        assert reported[case_id]["both_broken"] == both
    assert summary["qc"] == combo["qc"] == {"runs": 32, "passed": 32, "failed": 0}


def test_summary_keeps_size_facts_and_v030_history() -> None:
    """Size facts, evidence status and v0.3.0 history are frozen facts."""
    summary = _summary()
    size = summary["size"]
    assert size["source_size_bytes"] == 3782355
    assert size["max_output_bytes"] == 50000000
    assert size["limit_formula"] == "min(max_output_bytes, 2 * source_size_bytes)"
    assert size["limit_bytes"] == 7564710
    assert size["actual_bytes"] == {
        "weak": 3613560,
        "medium": 3616296,
        "strong": 3621437,
    }
    assert size["ratio_to_source"] == {
        "weak": 0.955,
        "medium": 0.956,
        "strong": 0.957,
    }
    assert size["cap_hit"] is False
    assert size["status"] == "passed"
    assert size["oversize_deleted"] is False
    history = summary["history"]
    assert [entry["version"] for entry in history] == ["v0.3.0"]
    assert history[0]["effect"] == "audio_replace"
    assert history[0]["status"] == "rejected"
    assert history[0]["source"] == "calibration/reports/v0.3.0/summary.json"
    evidence = _load(EVIDENCE_JSON)
    assert evidence["status"] == "rejected"
    assert evidence["verdict"]["album_message_id"] == 1945
    assert evidence["effect_status"] == "rejected"


def test_audio_replace_absent_from_families_slots_and_sources() -> None:
    """Rejected audio_replace never entered families, slots or profiles."""
    assert all(family.id != "family/audio-replace" for family in FAMILIES)
    assert all(effect.name != "audio_replace" for family in FAMILIES for effect in family.effects)
    assert "family/audio-replace" not in SLOT_OPTIONS["audio"]
    for slot in CHANNEL_SLOTS:
        assert "family/audio-replace" not in SLOT_OPTIONS[slot]
    for relative in (
        "src/video_uniq_engine/render/profile_family_data.py",
        "src/video_uniq_engine/render/channel_profiles.py",
    ):
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert "audio_replace" not in text
        assert "audio-replace" not in text


def test_no_v040_approval_and_default_path_points_at_v070() -> None:
    """No v0.4.0 approval exists; the default approvals file is v0.8.0."""
    expected_default = Path("calibration/approvals/v0.8.0.json")
    assert not V040_APPROVAL.exists()
    assert expected_default == DEFAULT_APPROVALS_PATH
    for approval_path in (V01_APPROVAL, V02_APPROVAL, V030_APPROVAL):
        record = _load(approval_path)
        assert record["status"] == "approved"
        assert record["approved_profile_ids"]
    assert (
        load_approvals(ROOT / DEFAULT_APPROVALS_PATH)
        == _load(APPROVALS / "v0.8.0.json")["approved_profile_ids"]
    )


def test_v030_approval_ranges_slots_and_profiles_stay_frozen() -> None:
    """The v0.3.0 approval, bounds, slots and reports stay untouched."""
    approval = _load(V030_APPROVAL)
    summary = _load(V030_SUMMARY)
    assert approval["status"] == "approved"
    assert approval["report"] == "calibration/reports/v0.3.0/summary.json"
    assert approval["report_sha256"] == hashlib.sha256(V030_SUMMARY.read_bytes()).hexdigest()
    assert set(approval["approved_family_ids"]) <= {family.id for family in FAMILIES}
    assert approval["approved_profile_ids"] == sorted(
        profile["profile_id"] for profile in summary["profiles"]
    )
    assert all(set(summary["slots"][slot]) <= set(SLOT_OPTIONS[slot]) for slot in CHANNEL_SLOTS)
    families = {family.id: family for family in FAMILIES}
    rotate = {effect.name: effect.params for effect in families["family/rotate"].effects}
    assert rotate["rotate"]["rotate_max"] == 4.0
    wobble = {effect.name: effect.params for effect in families["family/rotation-wobble"].effects}
    assert wobble["rotation_wobble"]["rotation_wobble_depth_max"] == 2.0
    pip = {effect.name: effect.params for effect in families["family/pip-composite"].effects}
    assert pip["pip_composite"]["pip_self_blur_scale_max"] == 0.85
    assert pip["pip_composite"]["pip_self_blur_scale_min"] == 0.85


def test_version_and_release_are_superseded() -> None:
    """README matches the engine version and the rejected v0.4.0 stays historical."""
    assert __version__ != "0.4.0"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"Current release: `{__version__}`" in readme
    assert "Current release: `0.4.0`" not in readme
    assert "0.4.0" not in (ROOT / "src" / "video_uniq_engine" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "0.4.0" not in (ROOT / "tests" / "unit" / "cli" / "test_version.py").read_text(
        encoding="utf-8"
    )


def test_summary_has_no_forbidden_tokens() -> None:
    """Committed v0.4.0 reports contain no media, absolute paths or metrics."""
    _assert_forbidden(SUMMARY_JSON)
    _assert_forbidden(SUMMARY_MD)


def test_skill_records_v040_history_and_keeps_prior_rules() -> None:
    """The skill notes the rejected audio_replace and keeps earlier rules."""
    text = " ".join(SKILL.read_text(encoding="utf-8").split())
    for needle in (
        "v0.4.0",
        "audio_replace",
        "херня",
        "1945",
        "2026-12-28",
        QUOTE,
        "не добавляется",
    ):
        assert needle in text, needle
    for needle in (
        "чёрный ящик",
        "Tune и held-out",
        "Фиксированные слоты",
        "1080x1920",
        "max_output_bytes",
        "SELF-BLUR",
        "верхний предел",
    ):
        assert needle in text, needle
