"""Render orchestration: plan, one FFmpeg pass, QC and result publication."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from pathlib import Path

from video_uniq_engine.effects import compose_filter
from video_uniq_engine.effects.dct_pipe import run_dct_perturb
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.audio_prepass import run_audio_prepass
from video_uniq_engine.render.context import (
    _RunContext,
    completed_result,
    elapsed_ms,
    failed_result,
)
from video_uniq_engine.render.ffmpeg_cmd import run_render_ffmpeg
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import (
    LEGACY_PROFILE_ID,
    profile_from_job,
    profile_normalizes_geometry,
    resolve_profile,
)
from video_uniq_engine.render.publish import create_temp, sha256_file, write_result
from video_uniq_engine.render.qc_stage import run_qc_stage
from video_uniq_engine.render.seed import derive_seed
from video_uniq_engine.render.validate import (
    load_job,
    validate_paths,
    validate_render_paths,
    validate_source,
)
from video_uniq_engine.schemas.effect.models import AssetInput, ProfilePlan
from video_uniq_engine.schemas.job.models import RenderRequest
from video_uniq_engine.schemas.qc.models import OutputColor
from video_uniq_engine.utils.ffmpeg import ffmpeg_version, probe_media

__all__ = ["run_render", "run_render_request", "run_request_failure"]

_EXIT_OK = 0
_EXIT_FAILURE = 1


def run_render(job_path: Path, result_path: Path) -> int:
    """Run one legacy version 1 job and return the process exit code."""
    context = _RunContext(result_path=result_path, started=time.perf_counter())
    return _execute(context, lambda: _prepare_job(context, job_path))


def run_render_request(request: RenderRequest) -> int:
    """Run one production request and return the process exit code."""
    context = _RunContext(
        result_path=request.result,
        started=time.perf_counter(),
        request=request,
        profile_id=request.profile,
        copy_index=request.copy_index,
        attempt=request.attempt,
    )
    return _execute(context, lambda: _prepare_request(context, request))


def run_request_failure(
    result_path: Path,
    error: EngineError,
    *,
    profile: str | None = None,
) -> int:
    """Write a failed result for arguments rejected before a request exists."""
    context = _RunContext(
        result_path=result_path,
        started=time.perf_counter(),
        profile_id=profile,
    )
    _write_failure(context, error)
    return _EXIT_FAILURE


def _execute(context: _RunContext, prepare: Callable[[], None]) -> int:
    """Run prepare, render and finish with fail-closed result publication."""
    try:
        prepare()
        _render(context)
        _finish(context)
    except EngineError as exc:
        _discard_published_output(context)
        _write_failure(context, exc)
        return _EXIT_FAILURE
    except Exception as exc:  # noqa: BLE001 - the CLI must fail closed, never return success
        _diagnose(f"unexpected render failure: {type(exc).__name__}: {exc}")
        _discard_published_output(context)
        failure = EngineError("internal_error", f"{type(exc).__name__}: {exc}")
        _write_failure(context, failure)
        return _EXIT_FAILURE
    return _EXIT_OK


def _prepare_job(context: _RunContext, job_path: Path) -> None:
    """Load a legacy job, validate paths and derive its internal profile."""
    job = load_job(job_path)
    context.job = job
    validate_paths(job, context.result_path)
    profile = profile_from_job(job)
    context.profile = profile
    context.profile_id = LEGACY_PROFILE_ID
    context.recipe_version = profile.recipe_version
    context.copy_index = 0
    context.attempt = 0
    context.seed = job.seed
    _probe_source(context, job.input, allow_odd=profile_normalizes_geometry(profile))


def _prepare_request(context: _RunContext, request: RenderRequest) -> None:
    """Resolve the profile, validate paths, probe the source and derive the seed."""
    profile = resolve_profile(request.profile)
    context.profile = profile
    context.recipe_version = profile.recipe_version
    validate_render_paths(request.input, request.output, request.result)
    _probe_source(context, request.input, allow_odd=profile_normalizes_geometry(profile))
    assert context.source_sha256 is not None
    context.seed = derive_seed(
        context.source_sha256,
        profile.id,
        profile.recipe_version,
        request.copy_index,
        request.attempt,
    )


def _probe_source(context: _RunContext, path: Path, *, allow_odd: bool) -> None:
    """Probe and validate the source and record its digest."""
    context.ffmpeg_version = ffmpeg_version()
    probe_started = time.perf_counter()
    source = probe_media(path)
    context.probe_ms = elapsed_ms(probe_started)
    context.source = source
    validate_source(source, allow_odd=allow_odd)
    context.source_sha256 = sha256_file(path)


def _render(context: _RunContext) -> None:
    """Plan every profile effect and render one temporary file."""
    source = context.source
    profile = context.profile
    seed = context.seed
    version = context.ffmpeg_version
    assert source is not None and profile is not None
    assert seed is not None and version is not None
    plan = plan_profile(source, profile, seed, version)
    _store_plan(context, plan)
    has_audio = source.has_audio or plan.provides_audio
    context.filter_complex = compose_filter(plan.plans, has_audio=has_audio)
    output = _output_path(context)
    temporary = create_temp(output)
    prepass_temp = _prepass_temp(plan, output)
    try:
        render_started = time.perf_counter()
        try:
            main_input = _run_prepasses(
                plan,
                _input_path(context),
                prepass_temp,
                has_audio,
                plan.qc_profile.output_color,
            )
            run_render_ffmpeg(
                main_input,
                temporary,
                context.filter_complex,
                has_audio,
                output_color=plan.qc_profile.output_color,
                encoding=plan.encoding,
                extra_inputs=_extra_inputs(plan),
                source_start=plan.source_start,
                source_duration=plan.source_duration,
            )
        finally:
            context.render_ms = elapsed_ms(render_started)
        run_qc_stage(context, temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
        if prepass_temp is not None:
            prepass_temp.unlink(missing_ok=True)


def _prepass_temp(plan: ProfilePlan, output: Path) -> Path | None:
    """Create the temporary pre-pass file only when a pre-pass needs one.

    Audio replacement writes Matroska because the source video is copied
    without re-encoding; every other pre-pass keeps the MP4 suffix.
    """
    if plan.prepass_audio is not None:
        return create_temp(output, suffix=".tmp.mkv")
    if plan.prepass_filter_complex is not None or plan.prepass_dct is not None:
        return create_temp(output)
    return None


def _store_plan(context: _RunContext, plan: ProfilePlan) -> None:
    """Copy the immutable plan into the mutable run manifest context."""
    context.segments = plan.segments
    context.expected_duration = plan.expected_duration
    context.qc_profile = plan.qc_profile
    context.applied_effects = plan.effects
    context.source_start = plan.source_start
    context.source_duration = plan.source_duration
    context.frame_map = plan.frame_map
    context.time_map_digest = plan.time_map_digest
    context.expected_frame_count = plan.qc_profile.expected_frame_count
    context.expected_fps = plan.qc_profile.expected_fps
    context.expected_audio_duration = plan.qc_profile.expected_audio_duration
    context.expected_audio_streams = plan.qc_profile.expected_audio_streams
    context.expected_audio_sample_rate = plan.qc_profile.expected_audio_sample_rate
    context.expected_audio_channels = plan.qc_profile.expected_audio_channels
    context.expected_audio_channel_layout = plan.qc_profile.expected_audio_channel_layout


def _extra_inputs(plan: ProfilePlan) -> tuple[AssetInput, ...]:
    """Return every compositing asset input in composed stage order."""
    return tuple(asset for stage in plan.plans for asset in stage.extra_inputs)


def _run_prepasses(
    plan: ProfilePlan,
    main_input: Path,
    prepass_temp: Path | None,
    has_audio: bool,
    output_color: OutputColor | None,
) -> Path:
    """Run the planned graph, DCT or audio replacement pre-pass and return its input."""
    if prepass_temp is None:
        return main_input
    if plan.prepass_audio is not None:
        run_audio_prepass(main_input, prepass_temp, plan.prepass_audio)
        return prepass_temp
    if plan.prepass_dct is not None:
        run_dct_perturb(main_input, prepass_temp, plan.prepass_dct)
        return prepass_temp
    if plan.prepass_filter_complex is not None:
        run_render_ffmpeg(
            main_input,
            prepass_temp,
            plan.prepass_filter_complex,
            has_audio,
            output_color=output_color,
        )
        return prepass_temp
    return main_input


def _finish(context: _RunContext) -> None:
    """Measure the run and write a completed result document."""
    context.total_ms = elapsed_ms(context.started)
    write_result(context.result_path, completed_result(context))


def _write_failure(context: _RunContext, error: EngineError) -> None:
    """Write a failure result; never replace a result file that already exists."""
    context.total_ms = elapsed_ms(context.started)
    _diagnose(f"{error.code}: {error.message}")
    try:
        write_result(context.result_path, failed_result(context, error))
    except EngineError as write_error:
        _diagnose(f"could not write result: {write_error.message}")


def _discard_published_output(context: _RunContext) -> None:
    """Remove an output published earlier when a later stage fails."""
    if not context.output_published:
        return
    try:
        _output_path(context).unlink(missing_ok=True)
    except OSError as exc:
        _diagnose(f"could not remove published output: {exc}")
    context.output_published = False


def _input_path(context: _RunContext) -> Path:
    """Return the input path of either input mode."""
    if context.request is not None:
        return context.request.input
    assert context.job is not None
    return context.job.input


def _output_path(context: _RunContext) -> Path:
    """Return the output path of either input mode."""
    if context.request is not None:
        return context.request.output
    assert context.job is not None
    return context.job.output


def _diagnose(message: str) -> None:
    """Write one diagnostic line to standard error without a logging dependency."""
    sys.stderr.write(f"video-uniq-engine: {message}\n")
