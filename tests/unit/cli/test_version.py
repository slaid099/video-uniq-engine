"""Unit tests for the public package version."""

from video_uniq_engine import __version__


def test_version_is_bootstrap_release() -> None:
    """The package exposes the bootstrap release version."""
    assert __version__ == "0.1.0"
