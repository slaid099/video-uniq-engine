"""Command-line entry point for the video uniqueness engine."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from video_uniq_engine import __version__
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.dry_run import report_dry_run_error, run_dry_run
from video_uniq_engine.render.profiles import (
    profiles_manifest,
    register_production_profiles,
)
from video_uniq_engine.render.service import (
    run_render,
    run_render_request,
    run_request_failure,
)
from video_uniq_engine.render.validate import load_request

__all__ = ["main"]

_REQUEST_FIELDS = ("input", "output", "profile", "copy_index", "attempt")
_JOB_OVERRIDES = (*_REQUEST_FIELDS, "seed", "dry_run", "overlay_manifest", "max_output_bytes")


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
    _add_render_parser(subparsers)
    _add_profiles_parser(subparsers)
    return parser


def _add_render_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the render subcommand and its production request arguments."""
    render = subparsers.add_parser(
        "render",
        help="render one job or production request and write a result document",
    )
    render.add_argument("--job", type=Path, help="absolute path to a legacy v1 job JSON")
    render.add_argument(
        "--result",
        type=Path,
        required=True,
        help="absolute path to the result JSON",
    )
    render.add_argument("--input", type=Path, help="absolute path to the source video")
    render.add_argument("--output", type=Path, help="absolute path to the attempt output")
    render.add_argument("--profile", help="engine-owned profile id")
    render.add_argument("--copy-index", dest="copy_index", help="non-negative copy index")
    render.add_argument("--attempt", help="non-negative attempt number")
    render.add_argument("--seed", type=int, help="explicit 64-bit unsigned seed")
    render.add_argument(
        "--max-output-bytes",
        type=int,
        help="external output byte cap (positive integer)",
    )
    render.add_argument(
        "--overlay-manifest",
        type=Path,
        help="external overlay manifest JSON (absolute or relative path)",
    )
    render.add_argument(
        "--dry-run",
        action="store_true",
        help="validate and print the production render plan without rendering",
    )


def _add_profiles_parser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    """Add the profiles subcommand that prints the production manifest."""
    profiles = subparsers.add_parser(
        "profiles",
        help="print the production profile manifest",
    )
    profiles.add_argument(
        "--json",
        action="store_true",
        required=True,
        help="emit the manifest as JSON (required)",
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    register_production_profiles()
    args = _build_parser().parse_args(argv)
    if args.command == "render":
        return _run_render_command(args)
    if args.command == "profiles":
        return _run_profiles_command()
    return 0


def _run_profiles_command() -> int:
    """Write the production profile manifest and nothing else to stdout."""
    manifest = json.dumps(profiles_manifest(), ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write(f"{manifest}\n")
    return 0


def _run_render_command(args: argparse.Namespace) -> int:
    """Dispatch either the legacy job mode or the production request mode."""
    if args.job is not None:
        return _run_job_mode(args)
    return _run_request_mode(args)


def _run_job_mode(args: argparse.Namespace) -> int:
    """Reject profile overrides and run a legacy v1 job."""
    overrides = [
        name
        for name in _JOB_OVERRIDES
        if getattr(args, name) is not None and getattr(args, name) is not False
    ]
    if overrides:
        joined = ", ".join(f"--{name.replace('_', '-')}" for name in overrides)
        error = EngineError(
            "invalid_job",
            f"--job cannot be combined with {joined}",
            "validate",
        )
        return run_request_failure(args.result, error, profile=args.profile)
    return run_render(args.job, args.result)


def _run_request_mode(args: argparse.Namespace) -> int:
    """Build and run a production request without accepting engine internals."""
    missing = [name for name in _REQUEST_FIELDS if getattr(args, name) is None]
    if missing:
        joined = ", ".join(f"--{name.replace('_', '-')}" for name in missing)
        error = EngineError(
            "invalid_job",
            f"missing required arguments: {joined}",
            "validate",
        )
        if args.dry_run:
            return report_dry_run_error(error)
        return run_request_failure(args.result, error, profile=args.profile)
    payload = {
        "schema_version": 2,
        "input": args.input,
        "output": args.output,
        "profile": args.profile,
        "copy_index": args.copy_index,
        "attempt": args.attempt,
        "result": args.result,
        "seed": args.seed,
    }
    if args.overlay_manifest is not None:
        payload["overlay_manifest"] = str(args.overlay_manifest.resolve())
    if args.max_output_bytes is not None:
        payload["max_output_bytes"] = args.max_output_bytes
    try:
        request = load_request(payload)
    except EngineError as exc:
        if args.dry_run:
            return report_dry_run_error(exc)
        return run_request_failure(args.result, exc, profile=args.profile)
    if args.dry_run:
        return run_dry_run(request)
    return run_render_request(request)
