"""Command-line entry point for the video uniqueness engine."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from video_uniq_engine import __version__
from video_uniq_engine.render.service import run_render

__all__ = ["main"]


def _build_parser() -> argparse.ArgumentParser:
    """Build the argparse parser without reading any global configuration."""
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
    subparsers = parser.add_subparsers(dest="command")
    render = subparsers.add_parser(
        "render",
        help="render one job and write a result document",
    )
    render.add_argument("--job", type=Path, required=True, help="absolute path to the job JSON")
    render.add_argument(
        "--result",
        type=Path,
        required=True,
        help="absolute path to the result JSON",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = _build_parser().parse_args(argv)
    if args.command == "render":
        return run_render(args.job, args.result)
    return 0
