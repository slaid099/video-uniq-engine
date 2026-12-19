"""Unit tests for a successful production render request."""

from __future__ import annotations

import hashlib
import json
import shlex
from pathlib import Path

import pytest
from tests.fixtures.profiles import TEST_EFFECT_NAME
from tests.unit.render.request_helpers import (
    install_success_mocks,
    read_result,
    request,
)

from video_uniq_engine.render import dry_run, service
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


def test_explicit_seed_overrides_derivation_and_repeats_in_passport(
    test_profile: Profile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit seed is used verbatim and skip deriving another one."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    render_request = request(tmp_path, source, test_profile.id, seed=0)
    install_success_mocks(monkeypatch, source)
    monkeypatch.delenv("VIDEO_UNIQ_ENGINE_COMMIT", raising=False)

    def forbidden(*args: object, **kwargs: object) -> int:
        raise AssertionError("derive_seed must not run for an explicit seed")

    monkeypatch.setattr(service, "derive_seed", forbidden)

    assert service.run_render_request(render_request) == 0
    payload = read_result(render_request.result)

    assert payload["seed"] == 0
    assert payload["input_path"] == str(source)
    assert payload["output_path"] == str(render_request.output)
    assert payload["repeat_command"].startswith("video-uniq-engine render --seed 0 ")
    assert "--input " in payload["repeat_command"]
    assert payload["engine_commit"] == "unknown"


def test_engine_commit_reads_the_environment(
    test_profile: Profile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The passport records VIDEO_UNIQ_ENGINE_COMMIT or the unknown default."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    install_success_mocks(monkeypatch, source)
    monkeypatch.setenv("VIDEO_UNIQ_ENGINE_COMMIT", "deadbeef")
    marked = request(tmp_path, source, test_profile.id, stem="marked")
    assert service.run_render_request(marked) == 0
    monkeypatch.setenv("VIDEO_UNIQ_ENGINE_COMMIT", "")
    unmarked = request(tmp_path, source, test_profile.id, stem="unmarked")
    assert service.run_render_request(unmarked) == 0

    assert read_result(marked.result)["engine_commit"] == "deadbeef"
    assert read_result(unmarked.result)["engine_commit"] == "unknown"


def test_dry_run_prints_plan_without_rendering_or_writing(
    test_profile: Profile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Dry-run plans one explicit-seed request and leaves existing files alone."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    render_request = request(tmp_path, source, test_profile.id, seed=11)
    render_request.output.write_bytes(b"existing output")
    render_request.result.write_text('{"existing": true}', encoding="utf-8")
    install_success_mocks(monkeypatch, source)

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("dry-run must not render or run QC")

    monkeypatch.setattr(service, "run_render_ffmpeg", forbidden)
    monkeypatch.setattr(service, "run_qc_stage", forbidden)

    assert dry_run.run_dry_run(render_request) == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert set(payload) == {
        "dry_run",
        "profile",
        "recipe_version",
        "seed",
        "copy_index",
        "attempt",
        "effects",
        "repeat_command",
    }
    assert payload["dry_run"] is True
    assert payload["profile"] == test_profile.id
    assert payload["recipe_version"] == test_profile.recipe_version
    assert payload["seed"] == 11
    assert payload["copy_index"] == 3
    assert payload["attempt"] == 1
    assert [effect["name"] for effect in payload["effects"]] == [
        "segment_speed",
        TEST_EFFECT_NAME,
    ]
    assert all(effect["applied"] is True for effect in payload["effects"])
    assert payload["repeat_command"] == shlex.join(
        [
            "video-uniq-engine",
            "render",
            "--seed",
            "11",
            "--input",
            str(source),
            "--output",
            str(render_request.output),
            "--profile",
            test_profile.id,
            "--copy-index",
            "3",
            "--attempt",
            "1",
            "--result",
            str(render_request.result),
        ]
    )
    assert render_request.output.read_bytes() == b"existing output"
    assert render_request.result.read_text(encoding="utf-8") == '{"existing": true}'
    assert list(tmp_path.glob(".*.tmp.*")) == []
    assert captured.err == ""
