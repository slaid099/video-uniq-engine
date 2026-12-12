"""Unit tests for the CLI entry point."""

from pathlib import Path

import pytest

from video_uniq_engine import __version__
from video_uniq_engine.cli import main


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
