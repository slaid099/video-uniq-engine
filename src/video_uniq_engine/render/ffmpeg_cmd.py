"""Construction of the single FFmpeg render command."""

from __future__ import annotations

from pathlib import Path

from video_uniq_engine.schemas.job.models import Job
from video_uniq_engine.utils.ffmpeg import run_ffmpeg

__all__ = ["render_ffmpeg_args", "run_render_ffmpeg"]


def render_ffmpeg_args(
    job: Job,
    temporary: Path,
    filter_complex: str,
    has_audio: bool,
) -> list[str]:
    """Return the full argument list of the one render process."""
    args: list[str] = [
        "-v",
        "error",
        "-y",
        "-i",
        str(job.input),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
    ]
    if has_audio:
        args.extend(["-map", "[aout]"])
    args.extend(
        [
            "-map_metadata",
            "0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
        ]
    )
    if has_audio:
        args.extend(["-c:a", "aac", "-b:a", "192k"])
    args.extend(["-fps_mode", "vfr", "-movflags", "+faststart", str(temporary)])
    return args


def run_render_ffmpeg(
    job: Job,
    temporary: Path,
    filter_complex: str,
    has_audio: bool,
) -> None:
    """Run the single FFmpeg process that writes the temporary output."""
    run_ffmpeg(render_ffmpeg_args(job, temporary, filter_complex, has_audio))
