"""Dry-run planning preview without FFmpeg rendering, QC or file writes."""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render import service
from video_uniq_engine.render.context import _RunContext, effect_entries
from video_uniq_engine.schemas.job.models import RenderRequest

__all__ = ["report_dry_run_error", "run_dry_run"]


def run_dry_run(request: RenderRequest) -> int:
    """Validate, probe and plan one request, then print the plan as JSON."""
    context = _RunContext(
        result_path=request.result,
        started=time.perf_counter(),
        request=request,
        profile_id=request.profile,
        copy_index=request.copy_index,
        attempt=request.attempt,
        seed=request.seed,
    )
    try:
        service._prepare_request(context, request, allow_existing=True)
        service._build_plan(context)
        payload = _dry_run_payload(context)
    except EngineError as exc:
        return report_dry_run_error(context.annotate_error(exc))
    except Exception as exc:  # noqa: BLE001 - dry-run fails closed without files
        service._diagnose(f"internal_error: {type(exc).__name__}: {exc}")
        return 1
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    sys.stdout.write("\n")
    return 0


def _dry_run_payload(context: _RunContext) -> dict[str, Any]:
    """Build the single stdout object describing the planned run."""
    effects = effect_entries(context, error_code=None)
    return {
        "dry_run": True,
        "profile": context.profile_id,
        "recipe_version": context.recipe_version,
        "seed": context.seed,
        "copy_index": context.copy_index,
        "attempt": context.attempt,
        "effects": [effect.model_dump(mode="json") for effect in effects],
        "repeat_command": context.repeat_command(),
    }


def report_dry_run_error(error: EngineError) -> int:
    """Report a dry-run failure on stderr without touching any file."""
    service._diagnose(f"{error.code}: {error.message}")
    return 1
