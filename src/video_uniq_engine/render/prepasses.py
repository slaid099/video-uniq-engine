"""Optional pre-pass creation and execution helpers for one render."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from video_uniq_engine.render.audio_prepass import run_audio_prepass
from video_uniq_engine.render.publish import create_temp
from video_uniq_engine.schemas.effect.models import AssetInput, ProfilePlan
from video_uniq_engine.schemas.qc.models import OutputColor

__all__ = ["extra_inputs", "prepass_temp", "run_prepasses"]


def prepass_temp(plan: ProfilePlan, output: Path) -> Path | None:
    """Create the temporary pre-pass file only when a pre-pass needs one.

    Audio replacement writes Matroska because the source video is copied
    without re-encoding; every other pre-pass keeps the MP4 suffix.
    """
    if plan.prepass_audio is not None:
        return create_temp(output, suffix=".tmp.mkv")
    if plan.prepass_filter_complex is not None or plan.prepass_dct is not None:
        return create_temp(output)
    return None


def extra_inputs(plan: ProfilePlan) -> tuple[AssetInput, ...]:
    """Return every compositing asset input in composed stage order."""
    return tuple(asset for stage in plan.plans for asset in stage.extra_inputs)


def run_prepasses(
    plan: ProfilePlan,
    main_input: Path,
    temporary: Path | None,
    has_audio: bool,
    output_color: OutputColor | None,
    *,
    run_ffmpeg: Callable[..., None],
    run_dct: Callable[..., None],
) -> Path:
    """Run the planned graph, DCT or audio replacement pre-pass and return its input."""
    if temporary is None:
        return main_input
    if plan.prepass_audio is not None:
        run_audio_prepass(main_input, temporary, plan.prepass_audio)
        return temporary
    if plan.prepass_dct is not None:
        run_dct(main_input, temporary, plan.prepass_dct)
        return temporary
    if plan.prepass_filter_complex is not None:
        run_ffmpeg(
            main_input,
            temporary,
            plan.prepass_filter_complex,
            has_audio,
            output_color=output_color,
        )
        return temporary
    return main_input
