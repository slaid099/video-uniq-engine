"""Integration tests for generated profiles through the production CLI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.profiles import build_family, write_family_evidence

from video_uniq_engine.cli import main
from video_uniq_engine.render import profile_families, service
from video_uniq_engine.render.profiles import generate_profile

pytestmark = pytest.mark.integration


def _result(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _argv(
    source: Path,
    output: Path,
    result: Path,
    *,
    profile: str,
    attempt: int = 1,
    seed: int | None = None,
    dry_run: bool = False,
) -> list[str]:
    argv = [
        "render",
        "--input",
        str(source),
        "--output",
        str(output),
        "--profile",
        profile,
        "--copy-index",
        "3",
        "--attempt",
        str(attempt),
        "--result",
        str(result),
    ]
    if seed is not None:
        argv.extend(["--seed", str(seed)])
    if dry_run:
        argv.append("--dry-run")
    return argv


def test_generated_profile_renders_deterministically_with_approved_family(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An approved family generates a stable profile and replays its render."""
    write_family_evidence(tmp_path)
    monkeypatch.setattr(profile_families, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(profile_families, "FAMILIES", (build_family(),))
    expected = generate_profile("browser-42")

    first_output = tmp_path / "first.mp4"
    first_result = tmp_path / "first.json"
    second_output = tmp_path / "second.mp4"
    second_result = tmp_path / "second.json"
    assert (
        main(
            _argv(
                synthetic_source,
                first_output,
                first_result,
                profile="browser-42",
            )
        )
        == 0
    )
    assert (
        main(
            _argv(
                synthetic_source,
                second_output,
                second_result,
                profile="browser-42",
            )
        )
        == 0
    )
    first = _result(first_result)
    second = _result(second_result)

    assert first["status"] == "completed"
    assert first["profile"] == "browser-42"
    assert first["recipe_version"] == expected.recipe_version
    assert first["recipe_version"] == second["recipe_version"]
    assert first["seed"] == second["seed"]
    assert first["effects"] == second["effects"]
    assert first["segments"] == second["segments"]
    assert first["filter_complex"] == second["filter_complex"]
    assert first["output_sha256"] == second["output_sha256"]
    assert first_output.stat().st_size > 0
    assert second_output.stat().st_size > 0


def test_candidate_only_family_fails_before_probe_or_render(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production CLI rejects candidate-only generation without running FFmpeg."""
    candidate = build_family("family/candidate", status="candidate", evidence="")
    monkeypatch.setattr(profile_families, "FAMILIES", (candidate,))

    def forbidden(*args: object, **kwargs: object) -> Any:
        raise AssertionError("profile failure must not probe or render")

    monkeypatch.setattr(service, "probe_media", forbidden)
    monkeypatch.setattr(service, "run_render_ffmpeg", forbidden)
    output = tmp_path / "output.mp4"
    result = tmp_path / "result.json"

    assert (
        main(
            _argv(
                synthetic_source,
                output,
                result,
                profile="browser-42",
            )
        )
        == 1
    )
    payload = _result(result)

    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "profile_not_calibrated"
    assert payload["error"]["retryable"] is False
    assert payload["error"]["step"] == "validate"
    assert payload["profile"] == "browser-42"
    assert not output.exists()


def test_dry_run_reports_profile_not_calibrated_without_files(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Dry-run returns a clean stderr error and touches no output or result."""
    monkeypatch.setattr(profile_families, "FAMILIES", ())
    output = tmp_path / "output.mp4"
    result = tmp_path / "result.json"

    code = main(
        _argv(
            synthetic_source,
            output,
            result,
            profile="browser-42",
            dry_run=True,
        )
    )
    captured = capsys.readouterr()

    assert code == 1
    assert captured.out == ""
    assert captured.err.startswith("video-uniq-engine: profile_not_calibrated: ")
    assert not output.exists()
    assert not result.exists()
