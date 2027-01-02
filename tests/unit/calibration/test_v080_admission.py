"""Committed v0.8.0 admission: approval, evidence, classes, metadata and size."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.calibration.baseline_common import (
    DEFAULT_APPROVALS_PATH,
    load_approvals,
    resolve_profiles,
)
from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.render.channel_profiles import CHANNEL_SLOTS
from video_uniq_engine.render.profile_families import V080_PROFILE_BLUEPRINTS
from video_uniq_engine.render.profile_family_data import FAMILIES
from video_uniq_engine.render.resolution_class import (
    RESOLUTION_CLASS_SALT,
    RESOLUTION_CLASS_VERSION,
)
from video_uniq_engine.schemas.profile.models import ProfileFamily

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "calibration" / "reports" / "v0.8.0"
SUMMARY_JSON = REPORTS / "summary.json"
SUMMARY_MD = REPORTS / "summary.md"
EVIDENCE_JSON = REPORTS / "evidence.json"
EVIDENCE_MD = REPORTS / "evidence.md"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.8.0.json"
SKILL = ROOT / ".opencode" / "skills" / "effect-admission" / "SKILL.md"
FULL_HD = "full_hd_1080x1920"
HD = "hd_720x1280"
MUST_QUOTES = (
    "Go",
    "Короче, предлагаешь чистые метаданные, да",
    "в рамках одного канала нелогичнее ли делать одно и то же разрешение",
    "тогда будут ролики либо HD, либо Full HD",
    "Full HD обычно чаще всего в 1080",
    "устройство мы же решили не делать",
)
_FROZEN = (
    ("v0.1.0", "a", "03fbe410208934c8e1e56f78ace29a6e83997ddf2e9242cc1e6089235dbe052e"),
    ("v0.1.0", "s", "2d405ff25ff31df4137f73a85174e3bcfd58f163183017877e0d691d86ba8d22"),
    ("v0.2.0", "a", "e0cdeeb6cc9028c9fc54245d80cebe52a8d58282c6b400c4bd74062a6799c533"),
    ("v0.2.0", "s", "d18879184753d15f9eebf73b12721b9a5927612e49eeff814204d8b3e6042afa"),
    ("v0.2.0", "e", "765467b4aff6c4970de04394a90b736b9830467e557343d3cfefe0d09c52402d"),
    ("v0.3.0", "a", "52221013122c2bd796d57acad739538aa808af7b1f701a7324125f458fe7f18c"),
    ("v0.3.0", "s", "fbde25504de2c50ccb1a1fa81ddf8b20f43cdb48a62381f67622543deb93ba32"),
    ("v0.3.0", "e", "f98cc3eb3e2a5dd14a0d430cb19d50e33558042de53907551ce53686ca688028"),
    ("v0.4.0", "s", "21045f80343356a47f89f8bebb3949d41c030f1d6886bc963739cd5a911f9759"),
    ("v0.4.0", "e", "a7a7c3db952134759f9a3f54de8f8160aa12116faa3d0f692670444eb01cbb12"),
    ("v0.5.0", "a", "05d4d99b46d0d5b99ea943c378f9dce28f0dc4d67f065f15c93a5e1954101608"),
    ("v0.5.0", "s", "a78fd757e5ad380c9d3c3efe339f2f1eb16fd221acf5b031bb3616b0c60a14fa"),
    ("v0.5.0", "e", "8ba7244446143b43462bf07910b06448eb492ee1c9e24edb8770275119139413"),
    ("v0.6.0", "a", "b2f5159cc664e448d02f44e9154d17b0033aa09d84df4ce91111c52f79aac006"),
    ("v0.6.0", "s", "b6b6493d97c08fb364bfd22ebfcd16f0a231ec73e10e3164ca62e27f7afc0a95"),
    ("v0.6.0", "e", "fa6587ac229e8e74ce5d3e34a9fda8013a510550a347b66f23fdc6d3d2a350a7"),
    ("v0.7.0", "a", "229421b08bd451b38b41d9b60c47fe1339d3e3a52e1a852d0af9849d547421fa"),
    ("v0.7.0", "s", "ac9ddeca4c38ad4e83974ec9361cf4e15d4ba42a46a1bcd4f4f403f8881a6d23"),
    ("v0.7.0", "e", "ea3c5d4783b172a246e5029344be7f1051f44e50306a1aea292fdf1ada196762"),
)
_FROZEN_PATHS = {
    "a": "calibration/approvals/{version}.json",
    "s": "calibration/reports/{version}/summary.json",
    "e": "calibration/reports/{version}/evidence.json",
}
FROZEN_SHA256 = {
    _FROZEN_PATHS[artifact].format(version=version): digest for version, artifact, digest in _FROZEN
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_approval_hashes_reports_and_lists_all_ids() -> None:
    """Approval points at the summary bytes and every approved id."""
    record = _load(APPROVAL)
    summary = _load(SUMMARY_JSON)
    approved_families = sorted(family.id for family in FAMILIES if family.status == "approved")

    assert (
        record["schema_version"],
        record["version"],
        record["status"],
        record["approver"],
        record["date"],
    ) == (1, "v0.8.0", "approved", "user", "2027-01-02")
    assert record["report"] == "calibration/reports/v0.8.0/summary.json"
    assert record["report_sha256"] == _sha256(SUMMARY_JSON)
    assert record["report_markdown"] == "calibration/reports/v0.8.0/summary.md"
    assert record["report_markdown_sha256"] == _sha256(SUMMARY_MD)
    assert record["approved_family_ids"] == approved_families
    assert len(record["approved_family_ids"]) == 29
    assert record["approved_profile_ids"] == sorted(V080_PROFILE_BLUEPRINTS)
    assert len(record["approved_profile_ids"]) == 40
    assert record["approved_profile_ids"] == [entry["profile_id"] for entry in summary["profiles"]]
    assert record["evidence"] == "calibration/reports/v0.8.0/evidence.json"
    assert record["evidence_sha256"] == _sha256(EVIDENCE_JSON)
    assert record["frozen_versions"] == [f"v0.{minor}.0" for minor in range(1, 8)]


def test_confirmation_carries_the_verbatim_user_decisions() -> None:
    """The confirmation is the 2027-01-02 Go and the four source quotes."""
    record = _load(APPROVAL)
    text = record["confirmation"]
    for quote in MUST_QUOTES:
        assert quote in text
    assert record["date"] == "2027-01-02"
    assert "два класса" in text
    assert "альбом" in text


def test_resolution_class_mapping_and_goldens() -> None:
    """The mapping is versioned, two-class, Full HD major and fully golden."""
    from tests.fixtures.resolution_classes import (
        CHANNEL_RESOLUTION_CLASS_GOLDENS,
        PROFILE_RESOLUTION_CLASS_GOLDENS,
    )

    record = _load(APPROVAL)["resolution_class"]
    assert record["mapping_version"] == RESOLUTION_CLASS_VERSION == "resolution-class-v1"
    assert record["salt"] == RESOLUTION_CLASS_SALT
    assert "sha256(salt + profile_id)" in record["algorithm"]
    assert record["threshold"] == {
        "buckets": 3,
        "hd_bucket": 2,
        "full_hd_buckets": [0, 1],
        "full_hd_share": 2 / 3,
    }
    assert set(record["classes"]) == {FULL_HD, HD}
    assert record["classes"][FULL_HD] == {"width": 1080, "height": 1920, "aspect": "9:16"}
    assert record["classes"][HD] == {"width": 720, "height": 1280, "aspect": "9:16"}
    assert record["skew"] == "full_hd_majority"
    assert record["source_independent"] is True
    assert record["no_other_classes"] is True
    assert record["no_device_or_fps_change"] is True
    assert record["goldens"] == PROFILE_RESOLUTION_CLASS_GOLDENS
    assert record["channel_goldens"] == {
        f"channel/{channel_id}": expected
        for channel_id, expected in CHANNEL_RESOLUTION_CLASS_GOLDENS.items()
    }
    values = list(record["goldens"].values())
    assert set(values) == {FULL_HD, HD}
    assert values.count(FULL_HD) == 31
    assert values.count(HD) == 9
    assert values.count(FULL_HD) > values.count(HD)
    assert set(record["profile_recipe_versions"]) == set(record["goldens"])


def test_metadata_policy_strips_every_source_artifact() -> None:
    """Metadata policy covers tags, chapters, stream tags, rotation and fps."""
    policy = _load(APPROVAL)["metadata_policy"]
    assert policy["strip_source_tags"] is True
    assert policy["strip_any_other_source_tags"] is True
    assert policy["strip_chapters"] is True
    assert policy["strip_stream_tags"] is True
    assert policy["container_args"] == ["-map_metadata", "-1"]
    assert policy["stream_args"] == ["-map_metadata:s", "-1"]
    assert policy["chapter_args"] == ["-map_chapters", "-1"]
    assert policy["rotation_tag"] == "rotate=0"
    assert policy["bitexact"] is True
    assert policy["bitexact_args"] == ["-fflags", "+bitexact", "-flags:v", "+bitexact"]
    assert policy["audio_bitexact"] == "-flags:a +bitexact"
    assert policy["rotation_preserved"] is True
    assert policy["rotate_zero_or_side_data_cleared"] is True
    assert policy["fps_policy"] == "source_unchanged"
    assert policy["device_policy"] == "out_of_scope"
    assert policy["classes_policy"] == "only_two_classes"
    assert set(policy["paths"]) == {
        "main_render",
        "dct_extract",
        "dct_prepass",
        "final_output",
    }
    assert {"title", "comment", "encoder", "creation_time", "device", "exif"} <= set(
        policy["source_tag_keys"]
    )
    assert policy["verification"]["chapters"] == "empty"
    assert policy["verification"]["rotation_side_data"] == "absent_or_zero"
    assert policy["engine_structural_tags"]["carry_source_values"] is False


def test_visual_and_format_approval_do_not_invent_an_album() -> None:
    """Both approvals quote the user and record album.sent/required=false."""
    record = _load(APPROVAL)
    visual = record["visual_approval"]
    resolution = record["format_resolution_approval"]
    assert visual["date"] == resolution["date"] == "2027-01-02"
    assert visual["album"] == resolution["album"]
    assert visual["album"]["sent"] is False
    assert visual["album"]["required"] is False
    assert visual["album"]["reason"]
    for quote in MUST_QUOTES:
        assert any(quote in message for message in visual["messages"])
    assert "sent_at" not in visual["album"]
    assert "message_ids" not in visual["album"]
    assert visual["range_semantics"]["verdict"] == "upper_bound"
    assert visual["preserved_rules"]["judge_pass_non_blocking"] is True
    assert visual["preserved_rules"]["frozen_v050_v060_v070"] is True
    assert resolution["metadata"]["decision"] == "approved"
    assert resolution["resolution"]["decision"] == "approved"
    assert resolution["resolution"]["skew"] == "full_hd_majority"
    assert resolution["resolution"]["no_device_change"] is True
    assert resolution["resolution"]["no_fps_change"] is True
    assert record["format_check"] == "passed"


def test_size_policy_and_checks_are_strict() -> None:
    """M, L and every recorded class render satisfy the strict size gate."""
    record = _load(APPROVAL)
    policy = record["size_policy"]
    assert policy["max_output_bytes"] == 50_000_000
    assert policy["limit_formula"] == "min(max_output_bytes, 2 * source_size_bytes)"
    assert policy["limit_bytes"] == min(policy["max_output_bytes"], 2 * policy["source_size_bytes"])
    assert {check["resolution_class"] for check in record["size_checks"]} == {FULL_HD, HD}
    for check in record["size_checks"]:
        assert check["actual_bytes"] < check["limit_bytes"]
        assert check["cap_hit"] is False
        assert check["status"] == "passed"


def test_class_is_a_profile_attribute_and_registry_counts_stay_frozen() -> None:
    """The class never enters ProfileFamily, FAMILIES or the effect registry."""
    assert "resolution_class" not in ProfileFamily.model_fields
    assert all(not hasattr(family, "resolution_class") for family in FAMILIES)
    assert len(V080_PROFILE_BLUEPRINTS) == 40
    assert len([family for family in FAMILIES if family.status == "approved"]) == 29
    assert len(EFFECT_REGISTRY) == 68
    assert len(CHANNEL_SLOTS) == 9
    assert not (ROOT / "src/video_uniq_engine/render/profile_family_v080.py").exists()
    assert not (ROOT / "calibration" / "cases" / "v0.8.0").exists()


def test_default_approval_is_v080_and_legacy_files_stay_loadable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The default is v0.8.0; every older approval stays explicit, v0.4.0 absent."""
    assert Path("calibration/approvals/v0.8.0.json") == DEFAULT_APPROVALS_PATH
    assert not (ROOT / "calibration" / "approvals" / "v0.4.0.json").exists()
    monkeypatch.chdir(ROOT)
    assert load_approvals(DEFAULT_APPROVALS_PATH) == _load(APPROVAL)["approved_profile_ids"]
    assert resolve_profiles(["calib/color-1"], DEFAULT_APPROVALS_PATH) == ["calib/color-1"]
    for version in ("v0.1.0", "v0.2.0", "v0.3.0", "v0.5.0", "v0.6.0", "v0.7.0"):
        path = ROOT / "calibration" / "approvals" / f"{version}.json"
        assert load_approvals(path) == _load(path)["approved_profile_ids"]


def test_frozen_v010_v070_artifacts_are_byte_identical() -> None:
    """Every older approval and report keeps its exact bytes."""
    for relative, expected in FROZEN_SHA256.items():
        assert _sha256(ROOT / relative) == expected, relative


def test_skill_documents_v080_policy() -> None:
    """The skill records the two classes, clean metadata and the new default."""
    text = " ".join(SKILL.read_text(encoding="utf-8").split())
    for needle in (
        "v0.8.0",
        "resolution-class-v1",
        "full_hd_1080x1920",
        "hd_720x1280",
        "scale-to-cover",
        "metadata",
        "map_metadata -1",
        "default approval — v0.8.0",
        "Альбом weak/medium/strong не требовался",
        "pass судьи не блокирует",
        "29/40/68/9",
    ):
        assert needle in text, needle
    assert "/home/" not in text and ".mp4" not in text
