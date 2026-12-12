"""Unit tests for a successful production render request."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from tests.fixtures.profiles import TEST_EFFECT_NAME
from tests.unit.render.request_helpers import (
    install_success_mocks,
    read_result,
    request,
)

from video_uniq_engine.render import service
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.render.seed import derive_seed


def test_request_renders_a_multi_effect_profile(
    test_profile: Profile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The profile composes segment speed and the test effect in order."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    render_request = request(tmp_path, source, test_profile.id)
    install_success_mocks(monkeypatch, source)

    assert service.run_render_request(render_request) == 0
    payload = read_result(render_request.result)
    source_sha256 = hashlib.sha256(b"source bytes").hexdigest()

    assert payload["schema_version"] == 2
    assert payload["status"] == "completed"
    assert payload["profile"] == test_profile.id
    assert payload["recipe_version"] == test_profile.recipe_version
    assert payload["copy_index"] == 3
    assert payload["attempt"] == 1
    assert payload["source_sha256"] == source_sha256
    assert payload["seed"] == derive_seed(
        source_sha256,
        test_profile.id,
        test_profile.recipe_version,
        3,
        1,
    )
    assert [effect["name"] for effect in payload["effects"]] == [
        "segment_speed",
        TEST_EFFECT_NAME,
    ]
    assert all(effect["applied"] is True for effect in payload["effects"])
    assert all(effect["reason"] is None for effect in payload["effects"])
    assert "trim=start=" in payload["filter_complex"]
    assert "hflip" in payload["filter_complex"]
    assert payload["segments"]
    assert payload["qc"]["passed"] is True
    assert render_request.output.read_bytes() == b"rendered bytes"


def test_same_request_tuple_is_reproducible_and_attempt_changes_it(
    test_profile: Profile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same tuple gives the same seed; another attempt gives another seed."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    install_success_mocks(monkeypatch, source)

    first = request(tmp_path, source, test_profile.id, attempt=1, stem="first")
    second = request(tmp_path, source, test_profile.id, attempt=1, stem="second")
    other = request(tmp_path, source, test_profile.id, attempt=2, stem="other")

    assert service.run_render_request(first) == 0
    assert service.run_render_request(second) == 0
    assert service.run_render_request(other) == 0
    first_payload = read_result(first.result)
    second_payload = read_result(second.result)
    other_payload = read_result(other.result)

    assert first_payload["seed"] == second_payload["seed"]
    assert first_payload["segments"] == second_payload["segments"]
    assert first_payload["filter_complex"] == second_payload["filter_complex"]
    assert first_payload["seed"] != other_payload["seed"]
    assert first_payload["segments"] != other_payload["segments"]
