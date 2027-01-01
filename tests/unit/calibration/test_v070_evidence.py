"""v0.7.0 evidence traceability, markdown facts and relative paths."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from video_uniq_engine.render.profile_family_v070 import V070_FAMILIES

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "calibration" / "reports" / "v0.7.0"
APPROVAL = ROOT / "calibration" / "approvals" / "v0.7.0.json"
SUMMARY = REPORTS / "summary.json"
EVIDENCE = REPORTS / "evidence.json"
EVIDENCE_MD = REPORTS / "evidence.md"
EQ = "audio_eq_tilt"
EXPAND = "audio_stereo_expand"
ROOM = "audio_room_reverb"
VERDICTS = {
    EQ: "Он несколько эффектов не прислал в телегу, одобряя всё по самому сильному.",
    EXPAND: "Он мне в телегу сейчас прислал, одобряю самый сильный вариант.",
    ROOM: "Одобряю по самому сильному.",
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_references(value: Any) -> set[str]:
    """Collect every relative case_file/case_source string in a document."""
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"case_file", "case_source"} and isinstance(item, str):
                found.add(item)
            found |= _case_references(item)
    elif isinstance(value, list):
        for item in value:
            found |= _case_references(item)
    return found


def test_every_case_reference_points_at_a_committed_case() -> None:
    """Lever and combo references resolve and name existing case ids."""
    documents = [_load(APPROVAL), _load(SUMMARY), _load(EVIDENCE)]
    references = set().union(*(_case_references(document) for document in documents))
    assert references
    for reference in references:
        path = Path(reference)
        assert not path.is_absolute(), reference
        assert ".." not in path.parts, reference
        assert (ROOT / path).is_file(), reference
    levers = _load(APPROVAL)["visual_approval"]["audio_levers"]
    for lever in levers:
        if "case_file" not in lever:
            continue
        cases = {case["id"] for case in _load(ROOT / lever["case_file"])["cases"]}
        assert set(lever["case_ids"]) <= cases, lever["effect"]
    new = {lever["effect"]: lever["case_file"] for lever in levers if lever["effect"] in VERDICTS}
    assert new == {
        EQ: "calibration/cases/v0.7.0/audio-eq-tilt.json",
        EXPAND: "calibration/cases/v0.7.0/audio-stereo-expand.json",
        ROOM: "calibration/cases/v0.7.0/audio-room-reverb.json",
    }
    combo = _load(APPROVAL)["combo"]
    assert (ROOT / combo["case_file"]).is_file()
    assert (ROOT / combo["case_source"]).is_file()
    for reference in _load(EVIDENCE)["reports"].values():
        assert (ROOT / reference).is_file(), reference


def test_evidence_md_carries_the_r16_facts() -> None:
    """The markdown keeps judge counts, verdicts, ranges, sizes and reruns."""
    text = EVIDENCE_MD.read_text(encoding="utf-8")
    evidence = _load(EVIDENCE)
    probe = evidence["probe"]
    for section in (
        "## Judge facts",
        "## Verdicts and upper bounds",
        "## Accepted ranges",
        "## Rejected",
        "## Size and format",
        "## Rerun",
    ):
        assert section in text, section
    assert evidence["corpus_manifest"] in text
    assert f"judge `{evidence['judge_version']}`" in text
    assert "both fingerprints kept everywhere" not in text
    for name in ("audio", "combo"):
        counts = probe[name]
        row = (
            f"| {counts['comparisons']} | {counts['passed']} | {counts['failed']} | "
            f"{counts['video_broken']} | {counts['audio_broken']} | {counts['both_broken']} |"
        )
        assert row in text, name
    assert probe["combo"]["video_broken"] == 11
    for verdict in VERDICTS.values():
        assert verdict in text
    for family in V070_FAMILIES:
        assert family.id in text
        for effect in family.effects:
            assert effect.name in text
    policy = evidence["size_policy"]
    for value in (policy["source_size_bytes"], policy["max_output_bytes"], policy["limit_bytes"]):
        assert f"{value} B" in text
    for check in evidence["size_checks"]:
        actual = check["actual_sizes_bytes"]["review_clip"]
        row = (
            f"| {actual} | {check['ratio_to_source']:.6f} | "
            f"{str(check['cap_hit']).lower()} | {check['status']} |"
        )
        assert row in text, check["effect"]
    for placeholder in ("$CORPUS_DIR", "$OUT", "$ASSETS", "$FFMPEG_DIR", "$UV_CACHE_DIR"):
        assert placeholder in text
    for command in evidence["rerun_commands"]:
        assert command in text


def test_v070_artifacts_are_relative_and_free_of_judge_metrics() -> None:
    """Committed v0.7.0 artifacts keep relative paths and no judge metrics."""
    artifacts = [
        APPROVAL,
        SUMMARY,
        REPORTS / "summary.md",
        EVIDENCE,
        EVIDENCE_MD,
    ]
    absolute = re.compile(r"/(?:home|tmp|users|root)/")
    for path in artifacts:
        text = path.read_text(encoding="utf-8")
        assert absolute.search(text) is None, path.name
        for token in ("/home/", "/tmp/", ".mp4", "@", "base64"):
            assert token not in text, (path.name, token)
        for metric in ("ssim", "psnr", "vmaf", "face_preservation", "face_crop"):
            assert metric not in text.lower(), (path.name, metric)
    assert SUMMARY.stat().st_size < 200_000
    assert (REPORTS / "summary.md").stat().st_size < 100_000
    assert EVIDENCE.stat().st_size < 200_000
    assert EVIDENCE_MD.stat().st_size < 100_000
