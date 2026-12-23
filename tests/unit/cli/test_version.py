"""Unit tests for the public package version."""

from video_uniq_engine import __version__


def test_version_is_production_release() -> None:
    """The package exposes the current production release version."""
    assert __version__ == "0.2.0"
