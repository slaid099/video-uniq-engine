"""Unit tests for the CLI entry point."""

import json
from pathlib import Path

import pytest
from tests.fixtures.profiles import TEST_PROFILE_ID

from video_uniq_engine import __version__
from video_uniq_engine.cli import main
from video_uniq_engine.render.profiles import (
    PROFILE_REGISTRY,
    UNIQ_OVERLAY_V1_ID,
    UNIQ_SEGMENT_SPEED_V1_ID,
    build_profile,
    profiles_manifest,
    resolve_profile,
)
from video_uniq_engine.schemas.job.models import ProfileEffect


def test_version_flag_prints_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    """`--version` prints the package version and exits successfully."""
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])

    assert excinfo.value.code == 0
    assert capsys.readouterr().out.strip() == __version__


def test_main_without_arguments_returns_success() -> None:
    """The bare command stays a successful no-op."""
    assert main([]) == 0


def test_render_command_dispatches_job_and_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`render` forwards both paths to the render orchestration."""
    calls: list[tuple[Path, Path]] = []

    def fake_run(job: Path, result: Path) -> int:
        calls.append((job, result))
        return 7

    monkeypatch.setattr("video_uniq_engine.cli.run_render", fake_run)
    job = tmp_path / "job.json"
    result = tmp_path / "result.json"

    assert main(["render", "--job", str(job), "--result", str(result)]) == 7
    assert calls == [(job, result)]


def test_render_requires_both_paths() -> None:
    """Missing arguments are an argparse usage error."""
    with pytest.raises(SystemExit) as excinfo:
        main(["render", "--job", "/tmp/job.json"])

    assert excinfo.value.code == 2


def test_unknown_command_is_a_usage_error() -> None:
    """Unknown subcommands exit with argparse's usage code."""
    with pytest.raises(SystemExit) as excinfo:
        main(["unknown"])

    assert excinfo.value.code == 2


def test_profiles_json_prints_only_the_production_manifest(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`profiles --json` prints the production manifest without test profiles."""
    test_only = build_profile(
        TEST_PROFILE_ID,
        (ProfileEffect(name="segment_speed"),),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, test_only.id, test_only)

    assert main(["profiles", "--json"]) == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert payload == profiles_manifest()
    assert [item["id"] for item in payload["profiles"]] == [
        UNIQ_OVERLAY_V1_ID,
        UNIQ_SEGMENT_SPEED_V1_ID,
    ]
    assert captured.err == ""
    assert resolve_profile(UNIQ_SEGMENT_SPEED_V1_ID).id == UNIQ_SEGMENT_SPEED_V1_ID


def test_profiles_requires_the_json_flag(capsys: pytest.CaptureFixture[str]) -> None:
    """`profiles` without `--json` is a clear usage error, never a traceback."""
    with pytest.raises(SystemExit) as excinfo:
        main(["profiles"])

    captured = capsys.readouterr()

    assert excinfo.value.code == 2
    assert captured.out == ""
    assert "--json" in captured.err
