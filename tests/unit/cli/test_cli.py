"""Unit tests for the CLI entry point."""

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
    """The bare command is a successful no-op in the bootstrap release."""
    assert main([]) == 0
