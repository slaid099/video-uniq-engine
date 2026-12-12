"""Command-line entry point for the video uniqueness engine."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from video_uniq_engine import __version__

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    parser = argparse.ArgumentParser(
        prog="video-uniq-engine",
        description="Deterministic video processing engine.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=__version__,
        help="print the engine version and exit",
    )
    parser.parse_args(argv)
    return 0
