"""Command-line entry point for the calibration corpus stand."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from video_uniq_engine.calibration.baseline import DEFAULT_APPROVALS_PATH, run_baseline
from video_uniq_engine.calibration.cases import load_cases
from video_uniq_engine.calibration.corpus import load_manifest, verify_corpus
from video_uniq_engine.calibration.sweep import run_sweep
from video_uniq_engine.exceptions import EngineError

__all__ = ["main"]


def _add_manifest_args(parser: argparse.ArgumentParser) -> None:
    """Add shared manifest and corpus directory arguments."""
    parser.add_argument("--manifest", type=Path, required=True, help="manifest JSON path")
    parser.add_argument(
        "--corpus-dir",
        type=Path,
        required=True,
        help="corpus root directory holding the relative manifest paths",
    )


def _add_verify_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register the ``verify`` subcommand."""
    verify = subparsers.add_parser(
        "verify",
        help="verify corpus files against the manifest bytes and SHA-256 digests",
    )
    _add_manifest_args(verify)


def _add_sweep_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register the ``sweep`` subcommand."""
    sweep = subparsers.add_parser(
        "sweep",
        help="render calibration cases across the corpus and write reports",
    )
    _add_manifest_args(sweep)
    sweep.add_argument("--cases", type=Path, required=True, help="cases JSON path")
    sweep.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="new or empty output directory for all stand artifacts",
    )
    sweep.add_argument(
        "--category",
        choices=("voice", "music"),
        help="optional corpus category filter",
    )
    sweep.add_argument(
        "--split",
        choices=("tune", "heldout"),
        default=None,
        help="optional corpus split filter",
    )
    sweep.add_argument(
        "--video-id",
        default=None,
        help="optional exact corpus entry id filter",
    )
    sweep.add_argument(
        "--no-contact-sheets",
        action="store_true",
        help="skip contact sheet rendering and leave the report field empty",
    )
    sweep.add_argument(
        "--overlay-manifest",
        type=Path,
        default=None,
        help="external overlay manifest JSON path",
    )
    sweep.add_argument(
        "--max-output-bytes",
        type=int,
        default=None,
        help="external output byte cap (positive integer)",
    )


def _add_baseline_inputs(parser: argparse.ArgumentParser) -> None:
    """Add baseline input, output and filter arguments."""
    _add_manifest_args(parser)
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="new or empty output directory for baseline reports",
    )
    parser.add_argument(
        "--approvals",
        type=Path,
        default=DEFAULT_APPROVALS_PATH,
        help="approvals JSON path with approved_profile_ids",
    )
    parser.add_argument(
        "--profiles",
        help="comma-separated profile ids overriding approved_profile_ids",
    )
    parser.add_argument(
        "--copies",
        type=int,
        default=3,
        help="number of copies per profile/video (copy_index 0..N-1)",
    )
    parser.add_argument(
        "--category",
        choices=("voice", "music"),
        help="optional corpus category filter",
    )
    parser.add_argument(
        "--split",
        choices=("tune", "heldout"),
        default=None,
        help="optional corpus split filter",
    )
    parser.add_argument(
        "--overlay-manifest",
        type=Path,
        default=None,
        help="external overlay manifest JSON path",
    )
    parser.add_argument(
        "--max-output-bytes",
        type=int,
        default=None,
        help="external output byte cap (positive integer)",
    )


def _add_baseline_judge(parser: argparse.ArgumentParser) -> None:
    """Add baseline renders-dir and judge arguments."""
    parser.add_argument(
        "--renders-dir",
        type=Path,
        help="existing sweep output directory to judge without rendering",
    )
    parser.add_argument(
        "--judge-cmd",
        default="content-id",
        help="command used to launch the Content ID judge (shlex-split, no shell)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="per-judge-call timeout in seconds",
    )


def _add_baseline_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register the ``baseline`` subcommand."""
    baseline = subparsers.add_parser(
        "baseline",
        help="evaluate approved profiles against a Content ID judge",
    )
    _add_baseline_inputs(baseline)
    _add_baseline_judge(baseline)


def _build_parser() -> argparse.ArgumentParser:
    """Build the argparse parser for ``python -m video_uniq_engine.calibration``."""
    parser = argparse.ArgumentParser(
        prog="python -m video_uniq_engine.calibration",
        description="Verify the real-video calibration corpus and run sweeps.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    _add_verify_parser(subparsers)
    _add_sweep_parser(subparsers)
    _add_baseline_parser(subparsers)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the calibration CLI and return the process exit code."""
    args = _build_parser().parse_args(argv)
    if args.command == "verify":
        return _run_verify(args)
    if args.command == "sweep":
        return _run_sweep(args)
    if args.command == "baseline":
        return _run_baseline(args)
    return 0


def _run_verify(args: argparse.Namespace) -> int:
    """Verify the corpus and print a JSON summary, exiting 0 only when fully valid."""
    try:
        manifest = load_manifest(args.manifest)
        summary = verify_corpus(manifest, args.corpus_dir)
    except EngineError as exc:
        _write_json({"ok": False, "error": {"code": exc.code, "message": exc.message}})
        return 1
    _write_json(summary)
    return 0 if summary["ok"] else 1


def _run_sweep(args: argparse.Namespace) -> int:
    """Run a sweep, print a JSON summary and exit 0 once reports are written."""
    try:
        manifest = load_manifest(args.manifest)
        cases = load_cases(args.cases)
        report = run_sweep(
            manifest,
            args.corpus_dir,
            cases,
            args.output_dir,
            category=args.category,
            split=args.split,
            video_id=args.video_id,
            contact_sheets=not args.no_contact_sheets,
            overlay_manifest=args.overlay_manifest,
            max_output_bytes=args.max_output_bytes,
        )
    except EngineError as exc:
        _write_json({"ok": False, "error": {"code": exc.code, "message": exc.message}})
        return 2 if exc.code == "video_id_not_found" else 1
    output_root = args.output_dir.resolve()
    summary: dict[str, Any] = {
        "ok": report["ok"],
        "output_dir": str(output_root),
        "report_json": str(output_root / "report.json"),
        "report_md": str(output_root / "report.md"),
        "totals": report["totals"],
    }
    _write_json(summary)
    return 0


def _run_baseline(args: argparse.Namespace) -> int:
    """Run the Content ID baseline and print a JSON summary once reports exist."""
    try:
        manifest = load_manifest(args.manifest)
        profiles = None
        if args.profiles is not None:
            profiles = args.profiles.split(",")
        report = run_baseline(
            manifest,
            args.corpus_dir,
            args.output_dir,
            approvals_path=args.approvals,
            profiles=profiles,
            copies=args.copies,
            renders_dir=args.renders_dir,
            judge_cmd=args.judge_cmd,
            timeout_s=args.timeout,
            category=args.category,
            split=args.split,
            overlay_manifest=args.overlay_manifest,
            max_output_bytes=args.max_output_bytes,
        )
    except EngineError as exc:
        _write_json({"ok": False, "error": {"code": exc.code, "message": exc.message}})
        return 1
    output_root = args.output_dir.resolve()
    summary: dict[str, Any] = {
        "ok": report["ok"],
        "output_dir": str(output_root),
        "baseline_json": str(output_root / "baseline.json"),
        "baseline_md": str(output_root / "baseline.md"),
        "totals": report["totals"],
    }
    _write_json(summary)
    return 0


def _write_json(payload: dict[str, Any]) -> None:
    """Write one JSON document followed by a newline to standard output."""
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
