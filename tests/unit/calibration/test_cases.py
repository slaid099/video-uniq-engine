"""Unit tests for calibration case document validation and profile building."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from video_uniq_engine.calibration.cases import build_case_profile, load_cases
from video_uniq_engine.exceptions import EngineError


def _write_cases(path: Path, payload: object) -> Path:
    """Write one case document JSON file."""
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_load_cases_builds_a_valid_registered_ready_profile(tmp_path: Path) -> None:
    """A valid case document builds one deterministic immutable profile."""
    document = {
        "cases": [
            {
                "id": "grain",
                "effects": [
                    {
                        "name": "noise_grain",
                        "params": {
                            "noise_grain_probability_min": 0.05,
                            "noise_grain_probability_max": 0.1,
                            "noise_grain_min": 1,
                            "noise_grain_max": 2,
                        },
                    }
                ],
                "attempts": [0, 2],
            }
        ]
    }
    path = _write_cases(tmp_path / "cases.json", document)

    cases = load_cases(path)
    profile = build_case_profile(cases[0])

    assert len(cases) == 1
    assert cases[0].id == "grain"
    assert cases[0].attempts == (0, 2)
    assert profile.id.startswith("calibration/grain-")
    assert profile.effects[0].name == "noise_grain"
    assert profile.effects[0].params["noise_grain_probability_min"] == 0.05


def test_load_cases_rejects_empty_duplicate_and_invalid_documents(tmp_path: Path) -> None:
    """Empty lists, duplicate ids, bad attempts and missing files fail clearly."""
    with pytest.raises(EngineError) as empty:
        load_cases(_write_cases(tmp_path / "empty.json", {"cases": []}))
    assert empty.value.code == "invalid_cases"

    duplicate = {
        "cases": [
            {"id": "same", "effects": [{"name": "noise_grain"}], "attempts": [0]},
            {"id": "same", "effects": [{"name": "noise_grain"}], "attempts": [0]},
        ]
    }
    with pytest.raises(EngineError) as duplicated:
        load_cases(_write_cases(tmp_path / "duplicate.json", duplicate))
    assert duplicated.value.code == "invalid_cases"

    for attempts in ([], [-1], [1.5], ["0"]):
        payload = {
            "cases": [{"id": "bad", "effects": [{"name": "noise_grain"}], "attempts": attempts}]
        }
        with pytest.raises(EngineError) as invalid:
            load_cases(_write_cases(tmp_path / f"attempts-{attempts!r}.json", payload))
        assert invalid.value.code == "invalid_cases"

    missing = tmp_path / "missing.json"
    with pytest.raises(EngineError) as not_found:
        load_cases(missing)
    assert not_found.value.code == "cases_not_found"

    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    with pytest.raises(EngineError) as invalid_json:
        load_cases(broken)
    assert invalid_json.value.code == "invalid_cases"


def test_load_cases_rejects_unknown_effect_and_invalid_params(tmp_path: Path) -> None:
    """Effect names and typed parameters are validated by the profile builder."""
    unknown = {
        "cases": [{"id": "unknown", "effects": [{"name": "no_such_effect"}], "attempts": [0]}]
    }
    with pytest.raises(EngineError) as unknown_error:
        load_cases(_write_cases(tmp_path / "unknown.json", unknown))
    assert unknown_error.value.code == "unknown_effect"

    invalid = {
        "cases": [
            {
                "id": "invalid-params",
                "effects": [
                    {
                        "name": "noise_grain",
                        "params": {"noise_grain_probability_min": 2.0},
                    }
                ],
                "attempts": [0],
            }
        ]
    }
    with pytest.raises(EngineError) as params_error:
        load_cases(_write_cases(tmp_path / "invalid.json", invalid))
    assert params_error.value.code == "invalid_job"


def test_checked_in_smoke_case_is_valid() -> None:
    """The committed smoke case uses a low-intensity noise_grain recipe."""
    cases = load_cases(Path("calibration/cases/smoke.json"))

    assert len(cases) == 1
    case = cases[0]
    assert case.attempts == (0,)
    assert [effect.name for effect in case.effects] == ["noise_grain"]
    params = case.effects[0].params
    assert params["noise_grain_probability_max"] <= 0.1
    assert params["noise_grain_max"] <= 2


def test_checked_in_manifest_matches_contract_counts() -> None:
    """The committed manifest lists 12 entries with five voice and seven music."""
    from video_uniq_engine.calibration.corpus import load_manifest

    manifest = load_manifest(Path("calibration/corpus/manifest.json"))
    categories = {"voice": 0, "music": 0}
    for entry in manifest.entries:
        categories[entry.category] += 1

    assert manifest.schema_version == 1
    assert len(manifest.entries) == 12
    assert categories == {"voice": 5, "music": 7}
    splits = Counter(entry.split for entry in manifest.entries)
    assert splits == {"tune": 8, "heldout": 4}
    heldout = {entry.id for entry in manifest.entries if entry.split == "heldout"}
    assert heldout == {"voice/53_02_07", "voice/53_02_08", "music/012", "music/013"}
